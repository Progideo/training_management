"""Signed paper sheet, entered once after the training by its trainer or supervisor.

The signatures are on the scanned sheet: the person entering it does not sign. Each
half-day gets the scanned sheet as its source and is confirmed at once; half-days
already signed online (mixed collection) are left as they are.
"""

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .training_evaluation import COORDINATOR, SUPERVISOR

MAX_SIZE = 10 * 1024 * 1024


class AttendancePaperSheet(models.AbstractModel):
    _inherit = "training.attendance.service"  # pylint: disable=consider-merging-classes-inherited  # paper entry is separate from online signing

    @api.private
    def _paper_sessions(self, delivery):
        """Paper or mixed sessions of the delivery whose sheet this user may enter."""
        user = self.env.user
        sessions = delivery.sudo().session_ids.filtered(
            lambda s: not s.cancelled and s.start_at and s.end_at and s.attendance_mode in ("paper", "mixed")
        )
        broad = user.has_group(COORDINATOR) or (
            user.has_group(SUPERVISOR) and user in delivery.sudo().evaluation_supervisor_ids
        )
        return sessions if broad else sessions.filtered(lambda s: s._control_partner() == user.partner_id)

    @api.private
    def _paper_open(self, sessions):
        """Entered once, after the training: every concerned session has ended."""
        return bool(sessions) and fields.Datetime.now() >= max(sessions.mapped("end_at"))

    @api.private
    def _paper_pending(self, presence):
        """Nothing recorded yet for this half-day: no online signature, sheet or decision."""
        return not presence or not presence.event_ids

    @api.private
    def _record_paper_sheet(self, delivery_id, marks, data, filename):
        """``marks``: {(session_id, enrollment_id, period_key): absent}. Returns the half-days recorded."""
        with self.env.cr.savepoint():
            delivery = self.env["training.dashboard.service"]._delivery(delivery_id)
            sessions = self._paper_sessions(delivery)
            if not sessions:
                raise AccessError(self.env._("Only the trainer or supervisor of this training enters its paper sheet."))
            if not self._paper_open(sessions):
                raise ValidationError(self.env._("Enter the paper sheet once the training has ended."))
            if not data or not filename:
                raise ValidationError(self.env._("Attach the scanned signed sheet."))
            if len(data) > MAX_SIZE:
                raise ValidationError(self.env._("The evidence file must not exceed 10 MB."))
            if not marks:
                raise ValidationError(self.env._("There is no half-day left to enter."))
            name = filename.replace("\\", "/").split("/")[-1]
            reason = self.env._("Signed paper sheet")
            recorded = 0
            for (session_id, enrollment_id, key), absent in marks.items():
                session = sessions.filtered(lambda s, sid=session_id: s.id == sid)
                if not session or key not in [p["key"] for p in self._periods(session)]:
                    raise AccessError(self.env._("This attendance record is unavailable."))
                if session.delivery_id.state not in ("confirmed", "ongoing", "delivered"):
                    raise ValidationError(self.env._("Attendance requires an active, non-cancelled scheduled session."))
                presence = self._presence(session, enrollment_id, key)
                if not self._paper_pending(presence):
                    continue  # signed online or already entered: never overwritten here
                period = self._period(session, key)
                first, last = (False, False) if absent else (period["start"], period["end"])
                self._event(presence, "paper", first, last, absent=absent, reason=reason, data=data, filename=name)
                self._event(presence, "validation", first, last, absent=absent, reason=reason)
                recorded += 1
            return recorded
