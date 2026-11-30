"""Trainer view: what the follow-up dashboard adds for the people who run the training."""

from odoo import api, fields, models
from odoo.tools.misc import format_datetime


class TrainingDashboardService(models.AbstractModel):
    _inherit = "training.dashboard.service"

    @api.private
    def _trainer_view(self, delivery, rows):
        """Banner, today's sessions, agenda, materials, to-do counts and participant notes.

        Called after ``_delivery`` authorized the user; sessions stay limited to ``_sessions``.
        """
        env, user = self.env, self.env.user
        now = fields.Datetime.now()
        tz = user.tz or "UTC"
        sessions = self._sessions(delivery).sorted("start_at")
        led = sessions.filtered(lambda s: user.partner_id in (s.instructor_id | s._control_partner()))
        validated = {}
        for row in rows:
            for line in row["attendance"]:
                count = validated.setdefault(line["session_id"], [0, 0])
                if line["applicable"]:
                    count[1] += 1
                    count[0] += bool(line["validated"])

        def session_row(session):
            done, expected = validated.get(session.id, (0, 0))
            return {
                "id": session.id,
                "name": session.name,
                "day": format_datetime(env, session.start_at, tz=tz, dt_format="EEE d MMM"),
                "hours": "%s–%s"
                % (
                    format_datetime(env, session.start_at, tz=tz, dt_format="HH:mm"),
                    format_datetime(env, session.end_at, tz=tz, dt_format="HH:mm"),
                ),
                "location": session.location or session.room_id.name or "",
                "remote": bool(session.meeting_url),
                "equipment": session.equipment or "",
                "validated": done,
                "expected": expected,
                "attendance_url": "/my/training-sessions/%s/attendance" % session.id if session in led else "",
                "today": session.start_at.date() <= now.date() <= session.end_at.date(),
                "past": session.end_at < now,
            }

        agenda = [session_row(s) for s in sessions]
        today = [row for row in agenda if row["today"]] or [row for row in agenda if not row["past"]][:1]
        # The trainer reaches the virtual classroom at any time: current or next session, else the last one.
        meeting = (
            led.filtered(lambda s: s.meeting_url and s.end_at >= now)[:1]
            or led.filtered("meeting_url").sorted("start_at", reverse=True)[:1]
        )
        program = delivery.program_id
        notes = {}
        if led:
            adaptations = (
                env["training.adaptation"].sudo().search([("enrollment_id", "in", delivery.enrollment_ids.ids)])
            )
            by_enrollment = {a.enrollment_id.id: a for a in adaptations}
            for enrollment in delivery.enrollment_ids.filtered(lambda e: e.state == "confirmed"):
                summary = enrollment.instructor_summary or ""
                instruction = by_enrollment.get(enrollment.id, env["training.adaptation"]).instructor_instruction or ""
                if summary or instruction:
                    notes[enrollment.id] = {"summary": summary, "instruction": instruction}
        dates = [
            format_datetime(env, value, tz=tz, dt_format="d MMMM y")
            for value in (sessions[:1].start_at, sessions[-1:].end_at)
            if value
        ]
        return {
            "trainer": bool(led),
            "title": program.course_id.name or program.title or delivery.name,
            "dates": " – ".join(dict.fromkeys(dates)),
            "places": ", ".join(dict.fromkeys(row["location"] for row in agenda if row["location"])),
            "participants": len(delivery.enrollment_ids.filtered(lambda e: e.state == "confirmed")),
            "today": today,
            "agenda": agenda,
            "meeting_url": meeting.meeting_url or "",
            "programme_url": "/web/content/%s?download=true" % program.pdf_attachment_id.id
            if program.pdf_attachment_id
            else "",
            "todo": {
                "attendance": len([r for r in rows if r["attendance_incomplete"]]),
                "evaluation": len([r for r in rows if r["evaluation_pending"]]),
                "feedback": len([r for r in rows if r["feedback_pending"]]),
                "overdue": len([r for r in rows if r["overdue"]]),
            },
            "notes": notes,
            "contact_email": delivery.company_id.email or "",
        }
