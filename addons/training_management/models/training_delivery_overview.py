from odoo import fields, models


class TrainingDelivery(models.Model):
    """Counters and shortcuts of the session form (UX review, 8 December 2026)."""

    _inherit = "training.delivery"  # pylint: disable=consider-merging-classes-inherited  # UX shortcuts kept apart from the business model

    overview_session_count = fields.Integer(string="Session Days", compute="_compute_overview_counts")
    overview_attendance_count = fields.Integer(string="Attendance Records", compute="_compute_overview_counts")
    overview_evaluation_count = fields.Integer(string="Evaluations", compute="_compute_overview_counts")
    overview_campaign_count = fields.Integer(string="Satisfaction", compute="_compute_overview_counts")
    overview_closure_count = fields.Integer(string="Closure Dossiers", compute="_compute_overview_counts")
    overview_complaint_count = fields.Integer(string="Complaints", compute="_compute_overview_counts")

    _OVERVIEW = {
        "overview_session_count": ("training.session", "delivery_id", [("cancelled", "=", False)]),
        "overview_attendance_count": ("training.attendance", "session_id.delivery_id", []),
        "overview_evaluation_count": ("training.evaluation.assignment", "delivery_id", []),
        "overview_campaign_count": ("training.feedback.campaign", "delivery_id", []),
        "overview_closure_count": ("training.closure", "delivery_id", []),
        "overview_complaint_count": ("training.complaint", "delivery_id", []),
    }

    def _compute_overview_counts(self):
        for name, (model, path, domain) in self._OVERVIEW.items():
            Model = self.env[model]
            readable = Model.has_access("read")
            for delivery in self:
                delivery[name] = (
                    Model.search_count([(path, "=", delivery.id), *domain]) if readable and delivery.id else 0
                )

    def _open_overview(self, field_name, title):
        self.ensure_one()
        model, path, domain = self._OVERVIEW[field_name]
        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": model,
            "view_mode": "list,form",
            "domain": [(path, "=", self.id), *domain],
            "context": {"default_delivery_id": self.id} if path == "delivery_id" else {},
        }

    def action_view_overview_sessions(self):
        action = self._open_overview("overview_session_count", self.env._("Session Days"))
        action["view_mode"] = "list,calendar,form"
        return action

    def action_view_overview_attendance(self):
        return self._open_overview("overview_attendance_count", self.env._("Attendance"))

    def action_view_overview_evaluations(self):
        return self._open_overview("overview_evaluation_count", self.env._("Evaluations"))

    def action_view_overview_campaigns(self):
        return self._open_overview("overview_campaign_count", self.env._("Satisfaction Campaigns"))

    def action_view_overview_closures(self):
        return self._open_overview("overview_closure_count", self.env._("Closure Dossiers"))

    def action_view_overview_complaints(self):
        return self._open_overview("overview_complaint_count", self.env._("Complaints"))

    def action_view_overview_enrollments(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("training_management.action_training_enrollments")
        action.update({"domain": [("delivery_id", "=", self.id)], "context": {"default_delivery_id": self.id}})
        return action
