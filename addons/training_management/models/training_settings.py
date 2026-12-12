"""Training Management settings for its own administrator (#76, 12 December 2026).

Odoo's general settings are reserved to Odoo administrators. The Training
Management administrator changes here the options of the training application
only: no other setting and no right outside the application.
"""

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

MANAGER = "training_management.group_training_manager"
QUALITY = "training_management.group_training_quality"


class TrainingCompanyComplaints(models.Model):
    _inherit = "res.company"  # pylint: disable=consider-merging-classes-inherited  # complaint defaults kept with the settings

    training_complaint_quality_id = fields.Many2one(
        "res.users",
        string="Default Complaint Intake Reviewer",
        help="Used by every session that has no reviewer of its own.",
    )
    training_complaint_response_days = fields.Integer(
        string="Default Complaint Response Target (Days)",
        default=10,
        help="Used by every session that has no response target of its own.",
    )


class TrainingSettings(models.TransientModel):
    _name = "training.settings"
    _description = "Training Management Settings"

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    tutoring = fields.Boolean(
        string="Tutoring",
        default=lambda self: self._tutoring_enabled(),
        help="Show the tutoring slots and included reservations to coordinators.",
    )
    complaint_quality_id = fields.Many2one(
        "res.users",
        string="Default Complaint Intake Reviewer",
        default=lambda self: self.env.company.sudo().training_complaint_quality_id,
        domain=lambda self: [("all_group_ids", "in", self.env.ref(QUALITY).ids), ("share", "=", False)],
    )
    complaint_response_days = fields.Integer(
        string="Default Complaint Response Target (Days)",
        default=lambda self: self.env.company.sudo().training_complaint_response_days,
    )

    @api.model
    def _require_manager(self):
        if not self.env.user.has_group(MANAGER):
            raise AccessError(self.env._("Only a Training Management administrator may change these settings."))

    @api.model
    def _tutoring_enabled(self):
        coordinator = self.env.ref("training_management.group_training_coordinator").sudo()
        return self.env.ref("training_management.group_training_tutoring") in coordinator.all_implied_ids

    def action_save(self):
        self.ensure_one()
        self._require_manager()
        if self.complaint_response_days < 1:
            raise ValidationError(self.env._("Choose a positive response target."))
        reviewer = self.complaint_quality_id
        if reviewer and (
            not reviewer.active or not reviewer.has_group(QUALITY) or self.company_id not in reviewer.company_ids
        ):
            raise ValidationError(self.env._("Choose an active quality reviewer and a positive response target."))
        if self.company_id not in self.env.user.company_ids:
            raise AccessError(self.env._("Choose one of your companies."))
        # Checked above: only these values, for the administrator's own company.
        self.company_id.sudo().write(
            {
                "training_complaint_quality_id": reviewer.id,
                "training_complaint_response_days": self.complaint_response_days,
            }
        )
        coordinator = self.env.ref("training_management.group_training_coordinator").sudo()
        tutoring = self.env.ref("training_management.group_training_tutoring").sudo()
        if self.tutoring and not self._tutoring_enabled():
            coordinator._apply_group(tutoring)
        elif not self.tutoring and self._tutoring_enabled():
            coordinator._remove_group(tutoring)
        return {"type": "ir.actions.client", "tag": "reload"}
