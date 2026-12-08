from odoo import fields, models


class TrainingProgramVersion(models.Model):
    """Shortcuts of the programme version form (UX review, 8 December 2026)."""

    _inherit = "training.program.version"  # pylint: disable=consider-merging-classes-inherited  # UX shortcuts kept apart from the business model

    overview_delivery_count = fields.Integer(string="Sessions", compute="_compute_program_counts")
    overview_material_count = fields.Integer(string="Private PDFs", compute="_compute_program_counts")

    def _compute_program_counts(self):
        for name, model in (
            ("overview_delivery_count", "training.delivery"),
            ("overview_material_count", "training.material"),
        ):
            Model = self.env[model]
            readable = Model.has_access("read")
            for program in self:
                program[name] = Model.search_count([("program_id", "=", program.id)]) if readable and program.id else 0

    def action_view_program_deliveries(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("training_management.action_training_deliveries")
        action.update({"domain": [("program_id", "=", self.id)], "context": {"default_program_id": self.id}})
        return action

    def action_view_program_materials(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Private PDFs"),
            "res_model": "training.material",
            "view_mode": "list,form",
            "domain": [("program_id", "=", self.id)],
            "context": {"default_program_id": self.id},
        }
