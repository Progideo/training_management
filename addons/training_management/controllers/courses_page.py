"""« My courses »: one page gathering what the signed-in person learns, teaches or manages.

Every list comes from the services that already authorize the destination pages;
this page only adds plain values (titles, dates, links) for rows the person can open.
Modules add their own sections or actions by overriding ``_courses_todo`` or
``_courses_values`` in a subclass of the participant portal controller.
"""

import re

from odoo import fields
from odoo.exceptions import AccessError
from odoo.http import request
from odoo.tools.misc import format_date, format_datetime

ROWS_SHOWN = 5


class TrainingCoursesMixin:
    """Values of the « My courses » page (/my/trainings)."""

    def _courses_values(self):
        env = request.env
        now = fields.Datetime.now()
        enrollments = env["training.document.policy"]._enrollments()
        active = enrollments.filtered(lambda e: e._effective_state() == "active")
        trainings = sorted(
            (self._course_training_row(enrollment, now) for enrollment in active),
            key=lambda row: (row["order"], row["sort"]),
        )
        # Finished trainings stay listed last, most recent first, with a read-only page.
        trainings += sorted(
            (self._course_finished_row(enrollment, now) for enrollment in enrollments.filtered(self._course_finished)),
            key=lambda row: row["sort"],
            reverse=True,
        )
        sessions = self._course_session_rows(now)
        company = [
            {
                "label": row["state"],
                "kind": "company",
                "name": row["name"],
                "detail": row["customer"],
                "url": "/my/company-trainings/%s" % row["id"],
                "button": env._("Manage"),
                "primary": False,
                "progress": False,
            }
            for row in env["training.company.service"]._rows()
        ]
        contributions = env["training.my.courses"]
        company += contributions._company_rows()
        online = sorted(contributions._online_rows(), key=lambda row: (not row["ongoing"], row["sort"]))
        for row in online:
            row.setdefault("kind", "ongoing" if row["ongoing"] else "upcoming")
            row.setdefault("primary", row["ongoing"])
        todo = sorted(self._courses_todo(active, now) + contributions._todo(), key=lambda item: item["sort"])
        for item in todo:
            item.setdefault(
                "kind", "regularize" if item["urgent"] else ("trainer" if item["role"] == "trainer" else "upcoming")
            )
            item.setdefault("label", item["tag"])
            item.setdefault("name", item["title"])
            item.setdefault("primary", item["urgent"])
            item.setdefault("progress", False)
        supervision = self._course_supervision_rows(now)
        roles = [
            role
            for role, present in (
                ("participant", bool(trainings or online)),
                ("trainer", bool(sessions)),
                ("company", bool(company)),
                ("supervisor", bool(supervision)),
            )
            if present
        ]
        paths = [self._course_path_row(path) for path in env["training.path.portal"]._rows()]
        paths += contributions._path_rows()
        links = env["training.portal.navigation"]._links()
        tutoring = self._course_tutoring_rows() if links.get("tutoring") else []
        upcoming = [row for row in trainings if row["next_at"]]
        return {
            "todo": todo,
            "trainings": trainings,
            "online": online,
            "online_url": contributions._online_url(),
            "sessions": sessions,
            "company": company,
            "roles": roles,
            "mixed_roles": len(roles) > 1,
            "next_session": min(upcoming, key=lambda row: row["next_at"]) if upcoming else False,
            "rows_shown": ROWS_SHOWN,
            "tutoring": tutoring,
            "paths": paths,
            "supervision": supervision,
            "training_links": links,
        }

    # ------------------------------------------------------------------ rows
    @staticmethod
    def _course_dates(start, end, tz):
        env = request.env
        first = format_date(env, fields.Datetime.context_timestamp(env.user.with_context(tz=tz), start).date())
        last = format_date(env, fields.Datetime.context_timestamp(env.user.with_context(tz=tz), end).date())
        return first if first == last else f"{first} → {last}"

    @staticmethod
    def _before(value):
        env = request.env
        local = fields.Datetime.context_timestamp(env.user, fields.Datetime.to_datetime(value))
        return env._("Before %(date)s", date=format_date(env, local.date(), date_format="d MMM"))

    def _course_training_row(self, enrollment, now):
        env = request.env
        delivery = enrollment.delivery_id
        sessions = delivery.session_ids.filtered(lambda s: not s.cancelled and s.start_at and s.end_at).sorted(
            "start_at"
        )
        coming = sessions.filtered(lambda s: s.end_at >= now)
        if not sessions or sessions[0].start_at > now:
            status, label, order = "upcoming", env._("Upcoming"), 1
        elif coming:
            status, label, order = "ongoing", env._("Ongoing"), 0
        else:
            status, label, order = "done", env._("Finished"), 2
        tz = delivery.timezone or env.user.tz or "UTC"
        details = []
        if sessions:
            details.append(self._course_dates(sessions[0].start_at, sessions[-1].end_at, tz))
        nxt = coming[:1]
        if nxt and status != "done":
            details.append(
                env._(
                    "next session %(date)s",
                    date=format_datetime(env, nxt.start_at, tz=tz, dt_format="EEE d MMM · HH:mm"),
                )
            )
        elif not sessions:
            details.append(env._("dates to be announced"))
        done = len(sessions - coming)
        return {
            "id": enrollment.id,
            "name": self._course_title(enrollment),
            "programme": self._course_title(enrollment),
            "status": status,
            "kind": status,
            "label": label,
            "button": env._("Open page"),
            "primary": status == "ongoing",
            "order": order,
            "sort": sessions[0].start_at if sessions else now,
            "detail": " · ".join(details),
            "progress": round(100 * done / len(sessions)) if status == "ongoing" and sessions else False,
            "next_at": nxt.start_at if nxt and status != "done" else False,
            "next_label": format_datetime(env, nxt.start_at, tz=tz, dt_format="EEE d MMM · HH:mm") if nxt else "",
            "url": f"/my/trainings/{enrollment.id}",
        }

    @staticmethod
    def _course_title(enrollment):
        """Name of the standard course; a programme version title only names the version."""
        program = enrollment.program_id
        return program.course_id.name or program.title

    @staticmethod
    def _delivery_title(delivery):
        """Name of the standard course of a training; the training name stays as a detail."""
        program = delivery.sudo().program_id
        return program.course_id.name or program.title or delivery.name

    @staticmethod
    def _course_finished(enrollment):
        """Whether an enrollment is kept as history: its training is closed or its access period is over.

        Only enrollments whose access was opened are kept, so a cancelled, replaced,
        suspended or revoked enrollment never comes back through this list.
        """
        delivery = enrollment.delivery_id
        if enrollment.state not in ("confirmed", "closed") or delivery.state == "cancelled":
            return False
        if enrollment.access_state != "active":
            return False
        return enrollment.state == "closed" or delivery.state == "closed" or enrollment._effective_state() == "expired"

    def _course_finished_row(self, enrollment, now):
        env = request.env
        row = self._course_training_row(enrollment, now)
        sessions = enrollment.delivery_id.session_ids.filtered(lambda s: not s.cancelled and s.start_at and s.end_at)
        tz = enrollment.delivery_id.timezone or env.user.tz or "UTC"
        row.update(
            status="done",
            kind="done",
            label=env._("Finished"),
            button=env._("View"),
            primary=False,
            order=3,
            progress=False,
            next_at=False,
            next_label="",
            detail=self._course_dates(min(sessions.mapped("start_at")), max(sessions.mapped("end_at")), tz)
            if sessions
            else "",
        )
        return row

    @staticmethod
    def _course_path_row(path):
        env = request.env
        done, total = path["completed"], path["total"]
        if total and done >= total:
            label, kind = env._("Finished"), "done"
        elif done:
            label, kind = env._("Ongoing"), "ongoing"
        else:
            label, kind = env._("Upcoming"), "upcoming"
        return {
            "label": label,
            "kind": kind,
            "name": path["name"],
            "detail": env._(
                "%(done)s of %(total)s modules completed · %(hours)s h", done=done, total=total, hours=path["hours"]
            ),
            "url": "/my/training-paths/%s" % path["id"],
            "button": env._("Open page"),
            "primary": kind == "ongoing",
            "progress": round(100 * done / total) if total and kind == "ongoing" else False,
        }

    def _course_supervision_rows(self, now):
        """Trainings the person supervises or reviews for quality, each linked to its follow-up dashboard.

        Only the trainings explicitly assigned to the person, never all trainings of the operator.
        """
        from ..models.training_evaluation import QUALITY, SUPERVISOR  # noqa: PLC0415

        env = request.env
        user = env.user
        rights = []
        if user.has_group(SUPERVISOR):
            rights.append([("evaluation_supervisor_ids", "in", user.ids)])
        if user.has_group(QUALITY):
            rights.append([("evaluation_quality_id", "=", user.id)])
        if not rights or user._is_public():
            return []
        domain = ["|"] * (len(rights) - 1) + [term for right in rights for term in right]
        domain = [
            ("company_id", "in", env.companies.ids),
            ("state", "in", ("confirmed", "ongoing", "delivered")),
        ] + domain
        dashboard = env["training.dashboard.service"]
        rows = []
        for delivery in env["training.delivery"].sudo().search(domain, order="id desc", limit=50):
            try:
                dashboard._delivery(delivery.id)
            except AccessError:
                continue
            sessions = delivery.session_ids.filtered(lambda s: not s.cancelled and s.start_at and s.end_at).sorted(
                "start_at"
            )
            if sessions and sessions[-1].end_at < now:
                label, kind = env._("Finished"), "done"
            elif sessions and sessions[0].start_at <= now:
                label, kind = env._("Ongoing"), "ongoing"
            else:
                label, kind = env._("Upcoming"), "upcoming"
            tz = delivery.timezone or user.tz or "UTC"
            rows.append(
                {
                    "label": label,
                    "kind": kind,
                    "name": self._delivery_title(delivery),
                    "detail": " · ".join(
                        filter(
                            None,
                            [
                                delivery.name,
                                self._course_dates(sessions[0].start_at, sessions[-1].end_at, tz) if sessions else "",
                            ],
                        )
                    ),
                    "url": f"/my/training-dashboard/{delivery.id}",
                    "button": env._("Follow-up"),
                    "primary": kind == "ongoing",
                    "progress": False,
                    "sort": sessions[0].start_at if sessions else now,
                }
            )
        return sorted(rows, key=lambda row: ({"ongoing": 0, "upcoming": 1, "done": 2}[row["kind"]], row["sort"]))

    def _course_session_rows(self, now):
        from .trainer_portal import TrainingTrainerPortal  # noqa: PLC0415

        env = request.env
        domain = TrainingTrainerPortal()._session_domain() + [("end_at", ">=", now)]
        sessions = env["training.session"].sudo().search(domain, order="start_at, id", limit=50)
        rows = []
        for session in sessions:
            tz = session.timezone or env.user.tz or "UTC"
            start = format_datetime(env, session.start_at, tz=tz, dt_format="EEE d MMM")
            hours = "%s – %s" % (
                format_datetime(env, session.start_at, tz=tz, dt_format="HH:mm"),
                format_datetime(env, session.end_at, tz=tz, dt_format="HH:mm"),
            )
            rows.append(
                {
                    "id": session.id,
                    "label": start,
                    "name": self._delivery_title(session.delivery_id),
                    "detail": " · ".join(filter(None, [session.delivery_id.name, session.name, hours])),
                    "ongoing": session.start_at <= now,
                    "kind": "ongoing" if session.start_at <= now else "upcoming",
                    "button": env._("Open page"),
                    "primary": False,
                    "progress": False,
                    "url": f"/my/training-sessions/{session.id}",
                }
            )
        return rows + self._course_led_done_rows(now)

    def _tutoring_overviews(self):
        """Participants followed as tutor, with what waits for the tutor (cached for the request)."""
        cache = getattr(request, "_training_tutoring_overviews", None)
        if cache is not None:
            return cache
        from .learning_portal import learning_values, tutor_overview  # noqa: PLC0415

        rows = []
        for enrollment in request.env["training.learning.service"]._tutored_enrollments()[:50]:
            learning = learning_values(enrollment, dt_format="d MMM")
            overview = tutor_overview(learning)
            submissions = [e for e in learning["entries"] if e["kind"] == "submission"]
            rows.append(
                {
                    "enrollment": enrollment,
                    "learning": learning,
                    "to_review": len(overview["to_review"]),
                    "questions": overview["questions"],
                    "last_submission": submissions[0]["date"] if submissions else False,
                }
            )
        request._training_tutoring_overviews = rows
        return rows

    def _course_tutoring_rows(self):
        env = request.env
        rows = []
        for item in self._tutoring_overviews():
            enrollment, learning = item["enrollment"], item["learning"]
            if item["to_review"]:
                label, kind = env._("%(count)s to correct", count=item["to_review"]), "regularize"
            elif item["questions"]:
                label, kind = env._("%(count)s question(s)", count=len(item["questions"])), "upcoming"
            else:
                label, kind = env._("Up to date"), "done"
            detail = [self._delivery_title(enrollment.delivery_id)]
            if learning["required"]:
                detail.append(
                    env._(
                        "%(complete)s / %(required)s required activities",
                        complete=learning["complete"],
                        required=learning["required"],
                    )
                )
            if item["last_submission"]:
                detail.append(env._("last submission: %s", item["last_submission"]))
            rows.append(
                {
                    "label": label,
                    "kind": kind,
                    "name": enrollment.participant_id.name,
                    "detail": " · ".join(detail),
                    "url": f"/my/training-tutoring/{enrollment.id}",
                    "button": env._("Open page"),
                    "primary": bool(item["to_review"] or item["questions"]),
                    "progress": False,
                    "order": 0 if item["to_review"] else 1 if item["questions"] else 2,
                }
            )
        return sorted(rows, key=lambda row: (row["order"], row["name"]))

    def _todo_tutoring(self, now):
        env = request.env
        items = []
        for item in self._tutoring_overviews():
            enrollment = item["enrollment"]
            url = f"/my/training-tutoring/{enrollment.id}"
            name = enrollment.participant_id.name
            if item["to_review"]:
                items.append(
                    {
                        "role": "trainer",
                        "tag": env._("To correct"),
                        "urgent": False,
                        "title": env._("Correct %(count)s submissions of %(name)s", count=item["to_review"], name=name)
                        if item["to_review"] > 1
                        else env._("Correct the submission of %s", name),
                        "detail": self._delivery_title(enrollment.delivery_id),
                        "url": url,
                        "button": env._("Correct"),
                        "sort": now,
                    }
                )
            if item["questions"]:
                question = item["questions"][-1]
                body = re.sub(r"<[^>]+>", " ", str(question["body"] or "")).strip()
                items.append(
                    {
                        "role": "trainer",
                        "tag": env._("Question"),
                        "urgent": False,
                        "title": env._("Answer %s", name),
                        "detail": "« %s »" % (body[:117] + "…" if len(body) > 120 else body),
                        "url": f"{url}#learning-entry-{question['id']}",
                        "button": env._("Answer"),
                        "sort": now,
                    }
                )
        return items

    def _course_led_done_rows(self, now):
        """Trainings whose sessions are all over: the way back to their follow-up dashboard."""
        from .trainer_portal import TrainingTrainerPortal  # noqa: PLC0415

        env = request.env
        sessions = env["training.session"].sudo().search(TrainingTrainerPortal()._session_domain())
        allowed = {row["id"] for row in env["training.dashboard.service"]._deliveries()}
        rows = []
        for delivery in sessions.delivery_id:
            led = sessions.filtered(lambda s, d=delivery: s.delivery_id == d)
            if delivery.id not in allowed or any(s.end_at >= now for s in led):
                continue
            first, last = min(led.mapped("start_at")), max(led.mapped("end_at"))
            tz = env.user.tz or "UTC"
            rows.append(
                {
                    "id": delivery.id,
                    "label": env._("Finished"),
                    "name": self._delivery_title(delivery),
                    "detail": " · ".join(
                        filter(
                            None,
                            [
                                delivery.name,
                                "%s – %s"
                                % (
                                    format_datetime(env, first, tz=tz, dt_format="d MMM y"),
                                    format_datetime(env, last, tz=tz, dt_format="d MMM y"),
                                ),
                            ],
                        )
                    ),
                    "ongoing": False,
                    "kind": "done",
                    "button": env._("Open page"),
                    "primary": False,
                    "progress": False,
                    "url": f"/my/training-dashboard/{delivery.id}",
                    "sort": last,
                }
            )
        return sorted(rows, key=lambda row: row["sort"], reverse=True)[:20]

    # ------------------------------------------------------------------ to do
    def _courses_todo(self, enrollments, now):
        """Actions waiting for the person, each linking to the page where it is done.

        Item keys: ``role`` (participant, trainer, company), ``tag``, ``urgent``,
        ``title``, ``detail``, ``url``, ``button`` and ``sort`` (a datetime).
        """
        return (
            self._todo_attendance(enrollments, now)
            + self._todo_attendance_review(now)
            + self._todo_evaluations(enrollments, now)
            + self._todo_practice(now)
            + self._todo_tutoring(now)
        )

    def _todo_attendance(self, enrollments, now):
        from .attendance_portal import AttendancePortal  # noqa: PLC0415

        env = request.env
        learning = env["training.learning.service"]
        service = env["training.attendance.service"]
        portal = AttendancePortal()
        expected = {env._("To declare"), env._("Declaration invalidated")}
        items = []
        for enrollment in enrollments.filtered(learning._is_participant):
            sessions = enrollment.delivery_id.session_ids.filtered(
                lambda s: not s.cancelled and s.start_at and s.start_at <= now and s.attendance_mode != "paper"
            )
            if not sessions:
                continue
            starts = {p["key"]: p["start"] for s in sessions for p in service._periods(s)}
            pending = [
                row
                for row in portal._participant_rows(sessions, enrollment)
                if row["state"] in expected and starts.get(row["period_key"], now) <= now
            ]
            if not pending:
                continue
            elapsed = all(row["elapsed"] for row in pending)
            if len(pending) == 1:
                title = env._("Sign your attendance: %(period)s", period=pending[0]["period"])
            else:
                title = env._("Sign your attendance: %(count)s half-days", count=len(pending))
            items.append(
                {
                    "role": "participant",
                    "tag": env._("To regularize") if elapsed else env._("Now"),
                    "urgent": True,
                    "title": title,
                    "detail": enrollment.delivery_id.name,
                    "url": f"/my/trainings/{enrollment.id}/attendance",
                    "button": env._("Sign"),
                    "sort": min(starts.get(row["period_key"], now) for row in pending),
                }
            )
        return items

    def _todo_attendance_review(self, now):
        from .attendance_portal import AttendancePortal  # noqa: PLC0415
        from .attendance_matrix import AttendanceMatrixPortal  # noqa: PLC0415
        from .trainer_portal import TrainingTrainerPortal  # noqa: PLC0415

        env = request.env
        domain = TrainingTrainerPortal()._session_domain() + [
            ("start_at", "<=", now),
            ("end_at", ">=", fields.Datetime.subtract(now, days=30)),
        ]
        sessions = env["training.session"].sudo().search(domain, order="start_at, id", limit=20)
        portal = AttendancePortal()
        partner = env.user.partner_id
        items = []
        # The trainer signs the attendance sheet once per training, from the start
        # of the last half-day he leads: one action per training, opening the grid.
        for delivery in sessions.delivery_id:
            led = delivery.session_ids.filtered(lambda s: not s.cancelled and s._control_partner() == partner)
            opens = AttendanceMatrixPortal._sheet_opens(led)
            if not opens or now < opens:
                continue
            enrollments = delivery.enrollment_ids.filtered(lambda e: e.state == "confirmed")
            pending = [
                row
                for session in sessions.filtered(lambda s, d=delivery: s.delivery_id == d)
                for row in portal._all_rows(session, enrollments)
                if row["review_url"] and row["has_source"] and not row["validated"] and row["can_review"]
            ]
            if not pending:
                continue
            items.append(
                {
                    "role": "trainer",
                    "tag": env._("To sign"),
                    "urgent": False,
                    "title": env._("Sign the attendance sheet: %(count)s signed half-days", count=len(pending))
                    if len(pending) > 1
                    else env._("Sign the attendance sheet: 1 signed half-day"),
                    "detail": delivery.name,
                    "url": f"/my/training-dashboard/{delivery.id}/attendance",
                    "button": env._("Sign"),
                    "sort": min(s.start_at for s in led),
                }
            )
        return items

    def _todo_evaluations(self, enrollments, now):
        env = request.env
        service = env["training.evaluation.service"]
        model = env["training.evaluation.assignment"].sudo()
        own = enrollments.filtered(env["training.learning.service"]._is_participant)
        visible = service._visible_domain()
        items = []
        for row in model.search(
            visible
            + [
                ("enrollment_id", "in", own.ids),
                ("submitted_at", "=", False),
                ("opens_at", "<=", now),
                ("due_at", ">=", now),
            ],
            order="due_at, id",
            limit=20,
        ):
            items.append(
                {
                    "role": "participant",
                    "tag": self._before(row.due_at),
                    "urgent": False,
                    "title": row.evaluation_id.name or row.name,
                    "detail": row.delivery_id.name,
                    "url": f"/my/training-evaluations/{row.id}",
                    "button": env._("Start"),
                    "sort": row.due_at,
                }
            )
        to_review = model.search(
            visible + [("enrollment_id", "not in", own.ids), ("submitted_at", "!=", False)],
            order="submitted_at, id",
            limit=50,
        ).filtered(lambda r: r.state == "submitted")
        reviewable = env["training.evaluation.assignment"]
        for row in to_review:
            try:
                service._assignment(row.id, evaluate=True)
            except Exception:  # noqa: BLE001 - not this person's to validate
                continue
            reviewable |= row
        for delivery in reviewable.delivery_id:
            rows = reviewable.filtered(lambda r, d=delivery: r.delivery_id == d)
            items.append(
                {
                    "role": "trainer",
                    "tag": env._("To validate"),
                    "urgent": False,
                    "title": env._("Validate %(count)s evaluations", count=len(rows))
                    if len(rows) > 1
                    else env._("Validate 1 evaluation"),
                    "detail": delivery.name,
                    "url": f"/my/training-evaluations/{rows[:1].id}",
                    "button": env._("Validate"),
                    "sort": min(rows.mapped("submitted_at")),
                }
            )
        return items

    def _todo_practice(self, now):
        env = request.env
        items = []
        for row in env["training.practice.action"]._portal_rows():
            if row["role"] != "participant" or row["state"] != "planned":
                continue
            due = row["due"]
            items.append(
                {
                    "role": "participant",
                    "tag": self._before(due) if due else "",
                    "urgent": bool(due and due <= fields.Date.context_today(env.user)),
                    "title": row["name"],
                    "detail": row["training"],
                    "url": f"/my/training-practice#practice_body_{row['id']}",
                    "button": env._("Open page"),
                    "sort": fields.Datetime.to_datetime(due) if due else now,
                }
            )
        return items

    # ------------------------------------------------------------ training page
    JOIN_BEFORE_MINUTES = 15

    def _training_page_values(self, enrollment, learning):
        """Summary, next session, to-do, agenda with attendance and evaluations of one enrollment."""
        env = request.env
        now = fields.Datetime.now()
        delivery = enrollment.delivery_id
        tz = env.user.tz or delivery.timezone or "UTC"
        row = self._course_training_row(enrollment, now)
        sessions = delivery.session_ids.filtered(lambda s: not s.cancelled and s.start_at and s.end_at).sorted(
            "start_at"
        )
        summary = self._training_summary(enrollment, sessions, tz, row)
        if learning["required"]:
            summary["progress"] = "%s / %s" % (learning["complete"], learning["required"])
        return {
            "summary": summary,
            # « Your path » appears only when this training is a module of a path.
            "path": env["training.path.portal"]._context(enrollment),
            "next_session": self._training_next_session(sessions, tz, now),
            "page_todo": self._training_page_todo(enrollment, learning, now),
            "agenda": self._training_agenda(enrollment, sessions, tz),
            "evaluations": self._training_evaluations(enrollment),
            **self._training_follow_up(enrollment),
        }

    def _training_follow_up(self, enrollment):
        """Sections kept on the page of an ongoing or finished training."""
        env = request.env
        values = {
            "documents": self._training_documents(enrollment),
            "practice": [
                row
                for row in env["training.practice.action"]._portal_rows()
                if row["enrollment_id"] == enrollment.id and row["role"] == "participant"
            ],
            "public_review": env["training.publication"]._participant_review_state(enrollment),
            # #81: offered only where a complaint can be received, never after typing it.
            "complaint_url": f"/my/training-complaints/new?enrollment_id={enrollment.id}"
            if env["training.enrollment"]
            .sudo()
            .search_count(env["training.quality.service"]._enrollment_domain() + [("id", "=", enrollment.id)], limit=1)
            and self._complaint_intake_ready(enrollment)
            else False,
        }
        values.update(env["training.portal.navigation"]._training_page_extra(enrollment))
        return values

    @staticmethod
    def _complaint_intake_ready(enrollment):
        reviewer, days = enrollment.delivery_id.sudo()._complaint_intake()
        return bool(reviewer and reviewer.active and days >= 1)

    @staticmethod
    def _training_documents(enrollment):
        env = request.env
        policy = env["training.document.policy"]
        return [
            {"name": d.filename, "url": f"/web/content/training.document/{d.id}/data/{d.filename}?download=true"}
            for d in env["training.document"]
            .sudo()
            .search([("dossier_id.enrollment_id", "=", enrollment.id)], order="created_at desc, id desc")
            if policy._can_read(d)
        ]

    @staticmethod
    def _training_summary(enrollment, sessions, tz, row):
        env = request.env
        hours = enrollment.program_id.duration_hours
        days = len(
            {fields.Datetime.context_timestamp(env.user.with_context(tz=tz), s.start_at).date() for s in sessions}
        )
        facts = [
            part
            for part in (
                env._("%(count)s days", count=days) if days > 1 else (env._("1 day") if days else ""),
                env._("%(hours)s h", hours=("%g" % hours)) if hours else "",
            )
            if part
        ]
        return {
            "label": row["label"],
            "kind": row["kind"],
            "programme": TrainingCoursesMixin._course_title(enrollment),
            "facts": " · ".join(facts),
            "dates": row["detail"].split(" · ")[0] if sessions else "",
            "trainers": ", ".join(sessions.instructor_id.mapped("name")),
            "progress": "",
        }

    def _training_finished_values(self, enrollment):
        """Read-only page of a finished training: summary, attendance, results and documents."""
        env = request.env
        now = fields.Datetime.now()
        delivery = enrollment.delivery_id
        tz = env.user.tz or delivery.timezone or "UTC"
        sessions = delivery.session_ids.filtered(lambda s: not s.cancelled and s.start_at and s.end_at).sorted(
            "start_at"
        )
        row = self._course_finished_row(enrollment, now)
        return {
            "name": delivery.name,
            "summary": self._training_summary(enrollment, sessions, tz, row),
            "agenda": self._training_agenda(enrollment, sessions, tz, history=True),
            "evaluations": self._training_evaluations(enrollment, history=True),
            **self._training_follow_up(enrollment),
        }

    def _training_next_session(self, sessions, tz, now):
        env = request.env
        session = sessions.filtered(lambda s: s.end_at >= now)[:1]
        if not session:
            return False
        opens = fields.Datetime.subtract(session.start_at, minutes=self.JOIN_BEFORE_MINUTES)
        return {
            "name": session.name,
            "when": "%s · %s – %s"
            % (
                format_datetime(env, session.start_at, tz=tz, dt_format="EEE d MMM"),
                format_datetime(env, session.start_at, tz=tz, dt_format="HH:mm"),
                format_datetime(env, session.end_at, tz=tz, dt_format="HH:mm"),
            ),
            "location": session.location or session.room_id.name or "",
            "remote": bool(session.meeting_url),
            # The link is given only from shortly before the start until the end of the session.
            "meeting_url": session.meeting_url if session.meeting_url and opens <= now <= session.end_at else False,
            "opens": format_datetime(env, opens, tz=tz, dt_format="EEE d MMM · HH:mm") if session.meeting_url else "",
        }

    def _training_page_todo(self, enrollment, learning, now):
        env = request.env
        items = self._todo_attendance(enrollment, now) + [
            item for item in self._todo_evaluations(enrollment, now) if item["role"] == "participant"
        ]
        for activity in learning["activities"]:
            if activity["available"] and not activity["complete"] and not activity["optional"]:
                items.append(
                    {
                        "role": "participant",
                        "tag": activity["deadline"] and env._("Before %(date)s", date=activity["deadline"]) or "",
                        "urgent": False,
                        "title": activity["name"],
                        "detail": activity["criterion_label"],
                        "url": "#learning-activity-%s" % activity["id"],
                        "button": env._("Open page"),
                        "sort": now,
                    }
                )
        for item in items:
            item.update(
                kind="regularize" if item["urgent"] else "upcoming",
                label=item["tag"],
                name=item["title"],
                primary=item["urgent"],
                progress=False,
            )
        return items

    def _training_agenda(self, enrollment, sessions, tz, history=False):
        from .attendance_portal import AttendancePortal  # noqa: PLC0415

        env = request.env
        learning = env["training.learning.service"]
        states = {}
        # ``history``: the caller already checked that this finished enrollment belongs to the person.
        if (history or learning._is_participant(enrollment)) and sessions:
            for row in AttendancePortal()._participant_rows(sessions, enrollment):
                key = row["period_key"]
                if key != "legacy":
                    states[key] = row["state"]
        rows = []
        for session in sessions:
            day = fields.Datetime.context_timestamp(env.user.with_context(tz=tz), session.start_at).date().isoformat()
            rows.append(
                {
                    "name": session.name,
                    "date": format_datetime(env, session.start_at, tz=tz, dt_format="EEE d MMM"),
                    "hours": "%s – %s"
                    % (
                        format_datetime(env, session.start_at, tz=tz, dt_format="HH:mm"),
                        format_datetime(env, session.end_at, tz=tz, dt_format="HH:mm"),
                    ),
                    "location": session.location
                    or session.room_id.name
                    or (env._("Virtual classroom") if session.meeting_url else ""),
                    "morning": states.get(f"{day}-am", ""),
                    "afternoon": states.get(f"{day}-pm", ""),
                }
            )
        return rows

    def _training_evaluations(self, enrollment, history=False):
        env = request.env
        service = env["training.evaluation.service"]
        # A finished enrollment is no longer active, so the participant domain no longer
        # covers it; its own assignments are listed read-only, without links.
        domain = (
            [("enrollment_id", "=", enrollment.id), ("company_id", "in", env.user.company_ids.ids)]
            if history
            else service._visible_domain() + [("enrollment_id", "=", enrollment.id)]
        )
        rows = []
        for row in env["training.evaluation.assignment"].sudo().search(domain, order="opens_at, id"):
            rows.append(
                {
                    "name": row.evaluation_id.name or row.name,
                    "state": service._state_label(row),
                    "dates": "%s → %s"
                    % (
                        format_date(
                            env, fields.Datetime.context_timestamp(env.user, row.opens_at).date(), date_format="d MMM"
                        ),
                        format_date(
                            env, fields.Datetime.context_timestamp(env.user, row.due_at).date(), date_format="d MMM"
                        ),
                    ),
                    "url": False if history else f"/my/training-evaluations/{row.id}",
                }
            )
        return rows
