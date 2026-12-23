"""Optional workshop attached to a native session activity."""

from uuid import uuid4
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.addons.training_lti import protocol


class Binding(models.Model):
    _name = "training.lti.binding"
    _description = "Association atelier et activité tutorée"
    _check_company_auto = True
    _rec_name = "activity_id"

    activity_id = fields.Many2one("training.learning.activity", required=True, check_company=True, ondelete="restrict")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    deployment_id = fields.Many2one("training.lti.deployment", required=True, check_company=True, ondelete="restrict")
    link = fields.Char(required=True, readonly=True, copy=False)
    enabled = fields.Boolean("Ouverture autorisée", default=True)
    revision = fields.Char(readonly=True, copy=False)
    _activity = models.Constraint("UNIQUE(activity_id)", "Activité déjà associée.")
    _link = models.Constraint("UNIQUE(link)", "Lien déjà associé.")

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            if {"link", "revision"} & vals.keys():
                raise AccessError(self.env._("Identifiants réservés à la plateforme."))
            activity = (
                self.env["training.learning.activity"]
                .browse(vals.get("activity_id") or self.env.context.get("default_activity_id"))
                .exists()
            )
            if not activity:
                raise ValidationError(self.env._("Activité requise."))
            activity.check_access("write")
            delivery = activity.delivery_id
            delivery._serialize()
            dep = (
                self.env["training.lti.deployment"]
                .browse(vals.get("deployment_id") or self.env.context.get("default_deployment_id"))
                .exists()
            )
            dep.check_access("read")
            company = activity.company_id
            if (
                activity.criterion == "evaluation"
                or not dep
                or company != self.env.company
                or vals.get("company_id", company.id) != company.id
                or activity.sudo().progress_ids
                or not available(dep.sudo(), company)
            ):
                raise ValidationError(self.env._("Choisissez un atelier actif avant le premier travail enregistré."))
            prepared.append(
                dict(
                    vals,
                    activity_id=activity.id,
                    deployment_id=dep.id,
                    company_id=company.id,
                    link=uuid4().hex,
                    revision=uuid4().hex,
                )
            )
        return super().create(prepared)

    def write(self, vals):
        if set(vals) != {"enabled"} or type(vals["enabled"]) is not bool:
            raise AccessError(self.env._("Seule la disponibilité de l’atelier peut être modifiée."))
        self.check_access("write")
        for row in self:
            row.activity_id.check_access("write")
            row.activity_id.delivery_id._require_coordinator()
            row.activity_id.delivery_id._serialize()
            if row.company_id != self.env.company:
                raise AccessError(self.env._("Société incompatible."))
            if vals["enabled"] and not available(row.sudo().deployment_id, row.company_id):
                raise ValidationError(self.env._("Atelier indisponible."))
        return super().write(dict(vals, revision=uuid4().hex))


def available(dep, company):
    return bool(
        dep
        and dep.enabled
        and dep.tool_id.enabled
        and dep.tool_id.issuer_id.enabled
        and company == dep.company_id == dep.tool_id.company_id == dep.tool_id.issuer_id.company_id
    )


class Activity(models.Model):
    _inherit = "training.learning.activity"

    @api.constrains("criterion")
    def _check_workshop_criterion(self):
        exams = self.filtered(lambda a: a.criterion == "evaluation")
        if exams and self.env["training.lti.binding"].sudo().search_count([("activity_id", "in", exams.ids)]):
            raise ValidationError(self.env._("Conservez une activité distincte pour l’examen."))

    def action_lti_workshop(self):
        self.ensure_one()
        self.check_access("write")
        self.delivery_id._require_coordinator()
        if self.criterion == "evaluation":
            raise ValidationError(self.env._("Choisissez une activité distincte de l’examen."))
        if self.company_id != self.env.company:
            raise AccessError(self.env._("Sélectionnez la société de la session."))
        row = self.env["training.lti.binding"].search([("activity_id", "=", self.id)], limit=1)
        if not row and self.sudo().progress_ids:
            raise ValidationError(self.env._("Cette activité contient déjà des travaux. Créez une autre activité."))
        return dict(
            type="ir.actions.act_window",
            name=self.env._("Atelier LTI"),
            res_model="training.lti.binding",
            views=[(False, "form")],
            target="new",
            res_id=row.id or False,
            context=dict(default_activity_id=self.id, default_company_id=self.company_id.id),
        )


class LearningService(models.AbstractModel):
    _inherit = "training.learning.service"

    @api.private
    def _lti_demo_allowed(self, enrollment):
        # One space per subject and link in Labs. Do not mix roles on a session.
        if not self._is_tutor(enrollment) or enrollment._effective_state() != "active":
            return False
        user = self.env.user
        return (
            not self.env["training.enrollment"]
            .sudo()
            .search_count(
                [
                    ("delivery_id", "=", enrollment.delivery_id.id),
                    "|",
                    ("user_id", "=", user.id),
                    ("participant_id", "=", user.partner_id.id),
                ],
                limit=1,
            )
        )

    @api.private
    def _rows(self, enrollment):
        rows = super()._rows(enrollment)
        participant = self._is_participant(enrollment)
        demo = self._lti_demo_allowed(enrollment)
        if not rows or not (participant or demo):
            return rows
        bindings = (
            self.env["training.lti.binding"]
            .sudo()
            .search(
                [
                    ("company_id", "=", enrollment.company_id.id),
                    ("activity_id.delivery_id", "=", enrollment.delivery_id.id),
                    (
                        "activity_id",
                        "in",
                        [r["id"] for r in rows if (demo or r["available"]) and r["criterion"] != "evaluation"],
                    ),
                ]
            )
        )
        by_activity = {b.activity_id.id: b for b in bindings}
        for row in rows:
            binding = by_activity.get(row["id"])
            if binding:
                ready = binding.enabled and available(binding.deployment_id, enrollment.company_id)
                state = "ready" if ready else "disabled"
                if demo:
                    row["lti_demo"] = state
                if participant and row["available"]:
                    row["lti_workshop"] = state
        return rows


class ManagementLaunch(models.AbstractModel):
    _inherit = "training.lti.launch"

    @api.private
    def _resolve(self, source, grant, resource, session, origin):
        if source not in ("tm", "tm_tutor"):
            return super()._resolve(source, grant, resource, session, origin)
        tutor = source == "tm_tutor"
        service = self.env["training.learning.service"]
        enrollment = service._enrollment(grant, tutor=tutor, lock=True)
        binding = self.env["training.lti.binding"].sudo().browse(resource).exists()
        if not binding or not binding.enabled or enrollment.company_id != binding.company_id:
            raise AccessError(self.env._("Atelier indisponible."))
        activity = binding.activity_id
        if (
            activity.delivery_id != enrollment.delivery_id
            or activity.company_id != enrollment.company_id
            or activity.criterion == "evaluation"
        ):
            raise AccessError(self.env._("Atelier indisponible."))
        if tutor:
            if not service._lti_demo_allowed(enrollment):
                raise AccessError(self.env._("Démonstration indisponible."))
        else:
            service._activity(enrollment, activity.id)
        dep = binding.deployment_id
        evidence = protocol.digest(str(grant), str(enrollment.delivery_id.id), str(enrollment.write_date))
        if tutor:
            # The native write fence increments even for an A -> B -> A reassignment.
            evidence = protocol.digest(evidence, str(enrollment.delivery_id.revision))
        revision = protocol.digest(str(activity.id), str(dep.id), binding.link, binding.revision or "legacy")
        return dep, (enrollment.company_id, self.env.user, session, evidence, revision, binding.link)
