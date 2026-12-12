"""Complaint defaults of the operating company, set in the Training Settings (#81)."""

from odoo import fields, models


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
