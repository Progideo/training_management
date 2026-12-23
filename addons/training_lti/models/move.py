"""An address change never transfers a registration to another provider."""

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .. import protocol, relocation
from .configuration import locked


class Move(models.Model):
    _name = "training.lti.move"
    _description = "Changement d’adresses LTI"
    _rec_name = "tool_id"
    _order = "id desc"

    tool_id = fields.Many2one("training.lti.tool", required=True, readonly=True, ondelete="restrict")
    company_id = fields.Many2one(related="tool_id.company_id", store=True)
    state = fields.Selection(
        [("draft", "Brouillon"), ("ready", "À confirmer"), ("done", "Appliqué"), ("back", "Annulé après application")],
        required=True,
        readonly=True,
        string="État",
    )
    before_revision = fields.Char(readonly=True)
    after_revision = fields.Char(readonly=True)
    old_login = fields.Char(readonly=True, required=True)
    old_redirects = fields.Text(readonly=True, required=True)
    old_targets = fields.Text(readonly=True, required=True)
    login = fields.Char("Initiation OIDC", required=True)
    redirects = fields.Text("Redirections", required=True)
    targets = fields.Text("Cibles par déploiement", required=True)
    reason = fields.Char("Motif")
    applied_by = fields.Many2one("res.users", readonly=True)
    applied_at = fields.Datetime(readonly=True)
    restored_by = fields.Many2one("res.users", readonly=True)
    restored_at = fields.Datetime(readonly=True)

    @api.model_create_multi
    def create(self, vals_list):  # pylint: disable=method-required-super  # Only a checked draft can be created.
        raise AccessError(self.env._("Commencez depuis la fiche du fournisseur."))

    def _guard(self, tool):
        if (
            self.env.su
            or not self.env.user.has_group("training_lti.group_lti_admin")
            or self.env.company != tool.company_id
        ):
            raise AccessError(self.env._("Administration LTI de la société courante requise."))
        locked(tool)

    def _current(self, tool):
        deps = self.env["training.lti.deployment"].search([("tool_id", "=", tool.id)], order="id")
        if not deps or tool.issuer_id.company_id != tool.company_id:
            raise ValidationError(self.env._("Vérifiez la société et les déploiements."))
        for dep in deps:
            locked(dep)
            if dep.company_id != tool.company_id:
                raise AccessError(self.env._("Société incompatible."))
        return deps, (tool.login_url, tool.redirects, "\n".join(f"{d.deployment_id} {d.target}" for d in deps))

    def _prepare(self, tool):
        self._guard(tool)
        _, (login, redirects, targets) = self._current(tool)
        row = super().create(  # pylint: disable=super-method-mismatch  # Checked draft.
            dict(
                tool_id=tool.id,
                state="draft",
                before_revision=tool.address_revision,
                after_revision=False,
                old_login=login,
                old_redirects=redirects,
                old_targets=targets,
                login=login,
                redirects=redirects,
                targets=targets,
                reason=False,
                applied_by=False,
                applied_at=False,
                restored_by=False,
                restored_at=False,
            )
        )
        return dict(type="ir.actions.act_window", res_model=self._name, res_id=row.id, views=[(False, "form")])

    def _at(self, state):
        locked(self)
        self._guard(self.tool_id)
        if self.state != state:
            raise ValidationError(self.env._("Cette étape est terminée. Rechargez le dossier."))

    def write(self, vals):
        if vals.keys() - {"login", "redirects", "targets", "reason"}:
            raise AccessError(self.env._("Historique protégé."))
        self._at("draft")
        return super().write(vals)

    def _plan(self, back=False):
        tool = self.tool_id
        deps, current = self._current(tool)
        old = self.old_login, self.old_redirects, self.old_targets
        new = self.login, self.redirects, self.targets
        revision = self.after_revision if back else self.before_revision
        if tool.address_revision != revision or current != (new if back else old):
            raise ValidationError(self.env._("Configuration modifiée. Préparez un nouveau dossier."))
        if not (self.reason or "").strip() or old == new:
            raise ValidationError(self.env._("Indiquez le motif et modifiez les adresses."))
        dest = old if back else new
        try:
            keys = deps.mapped("deployment_id")
            targets = relocation.checked(*dest, keys)
            protocol.require(list(targets) == keys and dest[2] == "\n".join(f"{k} {targets[k]}" for k in keys))
        except protocol.Refused:
            raise ValidationError(
                self.env._("Vérifiez les URL HTTPS, l’hôte unique et l’ordre des identifiants.")
            ) from None
        return deps, dest, targets

    def action_review(self):  # pylint: disable=missing-return  # No client action.
        self._at("draft")
        self._plan()
        super().write({"state": "ready"})  # pylint: disable=super-method-mismatch  # Private transition bypasses the public write guard.

    def _switch(self, back):  # pylint: disable=missing-return  # No client action.
        with self.env.cr.savepoint():
            self._at("done" if back else "ready")
            tool = self.tool_id
            if tool.enabled:
                raise ValidationError(self.env._("Désactivez le fournisseur avant la bascule."))
            deps, dest, targets = self._plan(back)
            tool._change_registration(login_url=dest[0], redirects=dest[1])
            for dep in deps:
                if dep.target != targets[dep.deployment_id]:
                    dep._move_target(targets[dep.deployment_id])
            deps._validate_deployment()
            if back:
                super().write(dict(state="back", restored_by=self.env.uid, restored_at=fields.Datetime.now()))  # pylint: disable=super-method-mismatch  # Private transition bypasses the public write guard.
            else:
                super().write(  # pylint: disable=super-method-mismatch  # Checked transition.
                    dict(
                        state="done",
                        after_revision=tool.address_revision,
                        applied_by=self.env.uid,
                        applied_at=fields.Datetime.now(),
                    )
                )

    def action_apply(self):
        self._switch(False)

    def action_restore(self):
        self._switch(True)
