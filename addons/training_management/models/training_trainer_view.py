"""Trainer view: what the follow-up dashboard adds for the people who run the training."""

from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools.misc import format_datetime

from .training_evaluation import COORDINATOR, SUPERVISOR


class TrainingTrainerReminder(models.Model):
    """Last reminder sent to the trainer for one attention point; earlier ones are not kept."""

    _name = "training.trainer.reminder"
    _description = "Trainer Reminder"

    delivery_id = fields.Many2one("training.delivery", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="delivery_id.company_id", store=True)
    key = fields.Char(required=True)
    sent_at = fields.Datetime(required=True)
    sent_by_id = fields.Many2one("res.users", required=True, ondelete="restrict")

    _unique_point = models.Constraint("unique(delivery_id, key)", "One reminder per attention point.")


class TrainingDashboardService(models.AbstractModel):
    _inherit = "training.dashboard.service"

    @api.private
    def _sheet_todo(self, sessions, agenda, now):
        controlled = sessions.filtered(lambda s: s._control_partner() == self.env.user.partner_id)
        service = self.env["training.attendance.service"]
        starts = [
            p["start"] for s in controlled.filtered(lambda s: s.start_at and s.end_at) for p in service._periods(s)
        ]
        # #111: count half-days per participant, not attendance records of each session.
        count = len({cell for row in agenda if row["led"] for cell in row["review_cells"]})
        if not starts or now < max(starts) or not count:
            return []
        return [{"to_review": count, "attendance_url": agenda[0]["attendance_url"]}]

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
        # Attendance is followed per half-day: expected participants, validated records, records to review.
        expected = {}
        for row in rows:
            for line in row["attendance"]:
                if line["applicable"]:
                    expected.setdefault(line["session_id"], set()).add(row["id"])
        records = {
            (r.session_id.id, r.period_key, r.enrollment_id.id): r
            for r in env["training.attendance"].sudo().search([("session_id", "in", sessions.ids)])
        }
        periods_of = {s.id: env["training.attendance.service"]._periods(s) for s in sessions}
        half_days = {}  # enrollment id -> [(label, status code)]

        def period_rows(session):
            result = []
            several_days = len({p["key"][:10] for p in periods_of[session.id]}) > 1
            for period in periods_of[session.id]:
                morning = period["key"].endswith("-am")
                label = period["label"] if several_days else (env._("Morning") if morning else env._("Afternoon"))
                people = expected.get(session.id, set())
                done = absent = 0
                pending = []
                for enrollment_id in people:
                    record = records.get((session.id, period["key"], enrollment_id)) or records.get(
                        (session.id, "legacy", enrollment_id)
                    )
                    if period["start"] > now:
                        code = "upcoming"
                    elif record and record.state == "validated":
                        done += 1
                        absent += bool(record.absent)
                        code = "absent" if record.absent else "present"
                    elif record:
                        code = "review"
                    else:
                        code = "missing"
                    if period["start"] <= now and not (record and record.state == "validated"):
                        pending.append((enrollment_id, period["key"]))
                    half_days.setdefault(enrollment_id, []).append(("%s · %s" % (session.name, period["label"]), code))
                result.append(
                    {
                        "label": label,
                        "heading": env._("%(label)s:", label=label),
                        "started": period["start"] <= now,
                        "validated": done,
                        "absent": absent,
                        "expected": len(people),
                        "to_review": len(people) - done if period["start"] <= now else 0,
                        "review_cells": pending,
                    }
                )
            return result

        def session_row(session):
            periods = period_rows(session)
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
                "equipment": session.equipment or "",
                "periods": periods,
                "validated": sum(p["validated"] for p in periods),
                "expected": sum(p["expected"] for p in periods),
                "to_review": sum(p["to_review"] for p in periods),
                # #111: a session cut at noon keeps one record per half-day and participant.
                "review_cells": [cell for p in periods for cell in p["review_cells"]],
                "review_labels": ", ".join(p["label"] for p in periods if p["to_review"]),
                # The attendance grid of the training; only the session trainer confirms.
                "attendance_url": "/my/training-dashboard/%s/attendance" % session.delivery_id.id,
                "led": session in led,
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
            # The banner says "I lead" for the session trainer; delegated attendance control alone does not.
            "instructor": bool(sessions.filtered(lambda s: s.instructor_id == user.partner_id)),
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
            "half_days": {
                enrollment_id: {
                    "lines": lines,
                    "present": sum(1 for _label, code in lines if code == "present"),
                    "absent": sum(1 for _label, code in lines if code == "absent"),
                    "due": sum(1 for _label, code in lines if code != "upcoming"),
                }
                for enrollment_id, lines in half_days.items()
            },
            # The trainer signs the attendance sheet once, from the start of the last half-day he controls.
            "control": self._sheet_todo(sessions, agenda, now),
            "todo": {
                "evaluation": len([r for r in rows if r["evaluation_pending"]]),
                "feedback": len([r for r in rows if r["feedback_pending"]]),
                "overdue": len([r for r in rows if r["overdue"]]),
            },
            "notes": notes,
            "contact_email": delivery.company_id.email or "",
            "trainer_names": ", ".join(sessions.instructor_id.mapped("name")),
        }

    @api.private
    def _supervises(self, delivery):
        user = self.env.user
        return user.has_group(COORDINATOR) or (
            user.has_group(SUPERVISOR) and user in delivery.sudo().evaluation_supervisor_ids
        )

    @api.private
    def _attention(self, delivery, rows, view):
        """Points computed for the supervisor; those the trainer must handle can be reminded."""
        env = self.env
        now = fields.Datetime.now()
        tz = env.user.tz or "UTC"
        sessions = {s.id: s for s in self._sessions(delivery)}
        instructors = (
            delivery.sudo().session_ids.filtered(lambda s: not s.cancelled).instructor_id
            | delivery.sudo().evaluation_instructor_ids
        )
        reminders = {
            r.key: r for r in env["training.trainer.reminder"].sudo().search([("delivery_id", "=", delivery.id)])
        }
        points = []
        for row in view["agenda"]:
            session = sessions[row["id"]]
            if session.end_at < now - timedelta(hours=24) and row["to_review"]:
                points.append(
                    {
                        "key": "attendance:%s" % session.id,
                        "label": env._("Attendance of %(session)s not reviewed", session=row["name"]),
                        "detail": env._("%(count)s attendance(s) to review", count=row["to_review"]),
                        "trainers": session.instructor_id,
                    }
                )
        late = sum(1 for r in rows for e in r["evaluations"] if e["late"])
        if late:
            points.append(
                {
                    "key": "evaluation",
                    "label": env._("%(count)s evaluation(s) overdue", count=late),
                    "detail": env._("To finish or validate"),
                    "trainers": instructors,
                }
            )
        for row in rows:
            absent = view["half_days"].get(row["id"], {}).get("absent", 0)
            if absent >= 2:
                points.append(
                    {
                        "key": "",
                        "label": env._("%(name)s: %(count)s half-day absences", name=row["name"], count=absent),
                        "detail": "",
                        "trainers": env["res.partner"],
                    }
                )
        for point in points:
            reminder = reminders.get(point["key"]) if point["key"] else None
            point["remindable"] = bool(point["key"] and point["trainers"])
            point["trainer_names"] = ", ".join(point["trainers"].mapped("name"))
            point["last"] = (
                {
                    "date": format_datetime(env, reminder.sent_at, tz=tz, dt_format="d MMM y, HH:mm"),
                    "by": reminder.sent_by_id.name,
                }
                if reminder
                else None
            )
        return points

    @api.private
    def _remind(self, delivery, key):
        """Send the reminder of one current attention point to its trainers, and keep only this one."""
        if not self._supervises(delivery):
            raise AccessError(self.env._("This training dashboard is unavailable."))
        rows = self._dashboard(delivery.id, state="confirmed")["rows"]
        view = self._trainer_view(delivery, rows)
        point = next((p for p in self._attention(delivery, rows, view) if p["key"] == key and p["remindable"]), None)
        if not point:
            raise ValidationError(self.env._("This attention point is no longer current."))
        user = self.env.user
        body = self.env._(
            "Reminder from %(name)s about %(training)s: %(point)s. Please handle it from your trainer screen.",
            name=user.name,
            training=delivery.name,
            point=point["label"],
        )
        delivery.sudo().message_post(
            body=body,
            partner_ids=point["trainers"].ids,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )
        reminders = self.env["training.trainer.reminder"].sudo()
        values = {"sent_at": fields.Datetime.now(), "sent_by_id": user.id}
        current = reminders.search([("delivery_id", "=", delivery.id), ("key", "=", key)], limit=1)
        current.write(values) if current else reminders.create(dict(values, delivery_id=delivery.id, key=key))
        return True
