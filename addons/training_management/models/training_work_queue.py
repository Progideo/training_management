from odoo import api, fields, models
from odoo.exceptions import AccessError

PHASES = [
    ("sales", "Sales"),
    ("planning", "Planning"),
    ("start", "Session Start"),
    ("delivery", "During the Session"),
    ("closure", "Closure"),
    ("quality", "Quality Follow-up"),
]


class TrainingWorkQueue(models.Model):
    """A card of the « Dashboard »: what is waiting for someone, by phase (8 December 2026).

    Each queue counts the records the current user may read; a click opens them."""

    _name = "training.work.queue"
    _description = "Training Work Queue"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    description = fields.Char(translate=True)
    phase = fields.Selection(PHASES, required=True)
    key = fields.Selection(
        [
            ("enrollment_requests", "Enrollment Requests"),
            ("expired_reservations", "Expired Reservations"),
            ("below_threshold", "Sessions below Threshold"),
            ("sessions_without_instructor", "Session Days without Instructor"),
            ("access_to_open", "Accesses to Open"),
            ("attendance_to_review", "Attendance to Review"),
            ("evaluations_to_validate", "Evaluations to Validate"),
            ("open_closures", "Open Closure Dossiers"),
            ("campaigns_to_close", "Campaigns to Close"),
            ("late_complaints", "Overdue Complaints"),
            ("late_improvements", "Overdue Improvement Actions"),
        ],
        required=True,
    )
    sequence = fields.Integer(default=10)
    group_ids = fields.Many2many("res.groups", string="Shown To")
    pending_count = fields.Integer(compute="_compute_pending_count")

    @api.private
    def _queue_records(self):
        self.ensure_one()
        now = fields.Datetime.now()
        definitions = {
            "enrollment_requests": ("training.enrollment", [("state", "=", "requested")], None),
            "expired_reservations": (
                "training.enrollment",
                [("state", "=", "reserved"), ("reservation_end", "<", now)],
                None,
            ),
            "below_threshold": (
                "training.delivery",
                [("state", "in", ("preparation", "confirmed")), ("kind", "=", "session"), ("start_at", ">=", now)],
                lambda r: r.below_threshold,
            ),
            "sessions_without_instructor": (
                "training.session",
                [("cancelled", "=", False), ("instructor_id", "=", False), ("start_at", ">=", now)],
                None,
            ),
            "access_to_open": (
                "training.enrollment",
                [
                    ("state", "=", "confirmed"),
                    ("access_state", "=", "unopened"),
                    ("commercially_authorized", "=", True),
                ],
                None,
            ),
            "attendance_to_review": (
                "training.attendance",
                [("session_id.delivery_id.state", "in", ("ongoing", "delivered"))],
                lambda r: r.state in ("pending", "anomaly"),
            ),
            "evaluations_to_validate": (
                "training.evaluation.assignment",
                [("delivery_id.state", "in", ("ongoing", "delivered"))],
                lambda r: r.state == "submitted",
            ),
            "open_closures": (
                "training.closure",
                [("state", "=", "open"), ("delivery_id.state", "in", ("delivered", "closed"))],
                None,
            ),
            "campaigns_to_close": ("training.feedback.campaign", [("state", "=", "open"), ("due_at", "<", now)], None),
            "late_complaints": ("training.complaint", [("overdue", "=", True)], None),
            "late_improvements": ("training.improvement", [("overdue", "=", True)], None),
        }
        model, domain, keep = definitions[self.key]
        Model = self.env[model]
        try:
            records = Model.search(domain)
        except AccessError:
            return Model
        return records.filtered(keep) if keep else records

    def _compute_pending_count(self):
        for queue in self:
            queue.pending_count = len(queue._queue_records())

    def action_open(self):
        self.ensure_one()
        records = self._queue_records()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": records._name,
            "view_mode": "list,form",
            "domain": [("id", "in", records.ids)],
            "context": {"create": False},
        }
