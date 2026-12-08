from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    group_training_tutoring = fields.Boolean(
        string="Tutoring",
        group="training_management.group_training_coordinator",
        implied_group="training_management.group_training_tutoring",
        help="Show the tutoring slots and included reservations to coordinators.",
    )
