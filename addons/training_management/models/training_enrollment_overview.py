from odoo import fields, models

COORDINATOR = "training_management.group_training_coordinator"


class TrainingEnrollment(models.Model):
    """Next step and shortcuts of the enrollment form (UX review, 8 December 2026)."""

    _inherit = "training.enrollment"  # pylint: disable=consider-merging-classes-inherited  # UX shortcuts kept apart from the business model

    next_step = fields.Char(compute="_compute_next_step", groups=COORDINATOR)
    overview_attendance_count = fields.Integer(
        string="Attendance Records", compute="_compute_enrollment_counts", groups=COORDINATOR
    )
    overview_evaluation_count = fields.Integer(
        string="Evaluations", compute="_compute_enrollment_counts", groups=COORDINATOR
    )

    def _compute_next_step(self):
        for enrollment in self:
            step = False
            if enrollment.state == "waiting":
                step = self.env._("Reserve a place when one is free.")
            elif enrollment.state in ("requested", "reserved"):
                step = (
                    self.env._("Validate the prerequisites.")
                    if enrollment.prerequisites == "pending"
                    else self.env._("Confirm the enrollment.")
                )
            elif enrollment.state == "confirmed" and enrollment.effective_access != "active":
                if not enrollment.commercially_authorized:
                    step = self.env._("Authorize the enrollment commercially.")
                elif not enrollment.user_id:
                    step = self.env._("Assign an active user account to the participant.")
                elif enrollment.access_state in ("unopened", "suspended"):
                    step = self.env._("Open the access when the participant is ready.")
            enrollment.next_step = step

    def _compute_enrollment_counts(self):
        models_paths = {
            "overview_attendance_count": "training.attendance",
            "overview_evaluation_count": "training.evaluation.assignment",
        }
        for name, model in models_paths.items():
            Model = self.env[model]
            readable = Model.has_access("read")
            for enrollment in self:
                enrollment[name] = (
                    Model.search_count([("enrollment_id", "=", enrollment.id)]) if readable and enrollment.id else 0
                )

    def _open_enrollment_records(self, model, title):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": model,
            "view_mode": "list,form",
            "domain": [("enrollment_id", "=", self.id)],
            "context": {"create": False},
        }

    def action_view_enrollment_attendance(self):
        return self._open_enrollment_records("training.attendance", self.env._("Attendance"))

    def action_view_enrollment_evaluations(self):
        return self._open_enrollment_records("training.evaluation.assignment", self.env._("Evaluations"))
