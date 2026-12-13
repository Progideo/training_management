from urllib.parse import urlencode

from odoo import http
from odoo.http import request
from odoo.tools.misc import format_datetime

from .material_portal import TrainingParticipantPortal
from .portal_utils import portal_period, portal_timezone_note, session_navigation


class TrainingTrainerPortal(http.Controller):
    @http.route(
        ["/my/training-sessions", "/my/training-sessions/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
        methods=["GET"],
    )
    def sessions(self, page=1, filterby="upcoming", **kwargs):
        # « My courses » lists the sessions led and, below, the finished trainings.
        return request.redirect("/my/trainings#courses_sessions", code=303)

    @http.route("/my/training-sessions/<int:session_id>", type="http", auth="user", website=True, methods=["GET"])
    def session(self, session_id, filterby="upcoming", page=1, **kwargs):
        filterby = filterby if filterby in ("upcoming", "past", "all") else "upcoming"
        try:
            page = max(1, int(page))
        except (TypeError, ValueError):
            page = 1
        records = (
            request.env["training.session"].sudo().search(self._session_domain() + [("id", "=", session_id)], limit=1)
        )
        if not records:
            raise request.not_found()
        # One screen per training for the trainer: the follow-up dashboard, when it is authorized.
        if any(d["id"] == records.delivery_id.id for d in request.env["training.dashboard.service"]._deliveries()):
            return TrainingParticipantPortal._private(
                request.redirect(f"/my/training-dashboard/{records.delivery_id.id}#session-{records.id}")
            )
        delivery = records.delivery_id
        return TrainingParticipantPortal._private(
            request.render(
                "training_management.portal_trainer_session",
                {
                    "session": self._session_rows(records, details=True)[0],
                    "title": delivery.program_id.course_id.name or delivery.program_id.title or delivery.name,
                    # Attendance control delegated to this person, who does not lead the session.
                    "delegated": records.instructor_id != request.env.user.partner_id,
                    "instructor": records.instructor_id.name if records.instructor_id else "",
                    "session_back": "/my/training-sessions?" + urlencode({"filterby": filterby, "page": page}),
                    "session_query": session_navigation({"filterby": filterby, "page": page}),
                    "training_links": request.env["training.portal.navigation"]._links(),
                    "dashboard_url": False,
                },
            )
        )

    def _session_domain(self):
        user = request.env.user
        delegated = request.env["training.session"]._delegated_session_ids(user.partner_id)
        return [
            "|",
            ("instructor_id", "=", user.partner_id.id),
            ("id", "in", delegated),
            ("company_id", "in", user.company_ids.ids),
            ("delivery_id.state", "in", ("confirmed", "ongoing", "delivered")),
            ("cancelled", "=", False),
        ]

    def _session_rows(self, sessions, details=False):
        # Whitelist plain values. Participant instructions are only fetched on
        # an individually authorized detail page, never for the entire list.
        user = request.env.user
        rows = []
        for session in sessions:
            participants = []
            if details:
                for enrollment in session.delivery_id.enrollment_ids.filtered(lambda item: item.state == "confirmed"):
                    adaptation = (
                        request.env["training.adaptation"]
                        .sudo()
                        .search([("enrollment_id", "=", enrollment.id)], limit=1)
                    )
                    participants.append(
                        {
                            "name": enrollment.participant_id.name,
                            "summary": enrollment.instructor_summary,
                            "instruction": adaptation.instructor_instruction,
                        }
                    )
            tz = user.tz or session.timezone
            zone = session.timezone or tz
            mode = dict(session._fields["mode"]._description_selection(request.env)).get(session.mode, "")
            hours = "%s – %s" % (
                format_datetime(request.env, session.start_at, tz=zone, dt_format="HH:mm"),
                format_datetime(request.env, session.end_at, tz=zone, dt_format="HH:mm"),
            )
            local = "%s – %s" % (
                format_datetime(request.env, session.start_at, tz=tz, dt_format="HH:mm"),
                format_datetime(request.env, session.end_at, tz=tz, dt_format="HH:mm"),
            )
            rows.append(
                {
                    # Wall-clock day and hours of the session, in its own time zone.
                    "day": format_datetime(request.env, session.start_at, tz=zone, dt_format="EEEE d MMMM y"),
                    "hours": hours,
                    # Only when the viewer's clock differs from the session's.
                    "local_hours": local if local != hours else "",
                    "mode": mode,
                    "id": session.id,
                    "name": session.name,
                    "delivery": session.delivery_id.name,
                    "start": format_datetime(request.env, session.start_at, tz=tz, dt_format="short"),
                    "end": format_datetime(request.env, session.end_at, tz=tz, dt_format="short"),
                    "period": portal_period(session.start_at, session.end_at, tz),
                    "timezone_note": portal_timezone_note(session.timezone or tz),
                    "timezone": tz,
                    "reference_timezone": session.timezone,
                    "location": session.location or session.room_id.name,
                    "meeting_url": session.meeting_url,
                    "equipment": session.equipment,
                    "participants": participants,
                    "materials": TrainingParticipantPortal._material_rows(session.delivery_id) if details else [],
                }
            )
        return rows
