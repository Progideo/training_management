"""Read-only attendance matrix and private, freshly authorized signature images."""

from datetime import date, timedelta

from odoo import http
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.http import request
from odoo.tools.misc import format_date

from .attendance_portal import AttendancePortal
from .material_portal import TrainingParticipantPortal


def attendance_cell(rows):
    """Project all constituent sessions; a drawing never means trainer approval."""
    count = len(rows)
    validated = sum(row["validated"] for row in rows)
    if not rows:
        code, label = "none", request.env._("Not scheduled")
    elif all(row["validated"] for row in rows):
        if all(row["absent"] for row in rows):
            code, label = "absent", request.env._("Absence validated")
        elif any(row["absent"] for row in rows):
            code, label = "partial", request.env._("Mixed attendance — all sessions reviewed")
        else:
            code, label = "validated", request.env._("Attendance validated")
    elif validated:
        code, label = "partial", request.env._("Partially validated — %(done)s/%(total)s", done=validated, total=count)
    elif any(row["invalidated"] for row in rows):
        code, label = "invalidated", request.env._("Declaration invalidated")
    elif any(row.get("anomaly") for row in rows):
        code, label = "anomaly", request.env._("Anomaly to review")
    elif not all(row["elapsed"] for row in rows):
        code, label = "future", request.env._("Upcoming")
    elif all(row["has_source"] for row in rows):
        code, label = "pending", request.env._("Declaration recorded — review expected")
    elif all(row["mode"] == "paper" for row in rows):
        code, label = "paper", request.env._("Signed paper expected")
    else:
        code, label = "declare", request.env._("To sign")
    signatures = {}
    for row in rows:
        for signature in row.get("signatures", []):
            signatures.setdefault((signature["digest"], signature["absent"]), signature)
    return {
        "code": code,
        "label": label,
        "rows": rows,
        "signatures": list(signatures.values()),
        "minutes": sum(row["minutes"] for row in rows),
    }


def attendance_matrix(rows, *, collective=False, people=None, start=None, view="week"):
    keys = sorted({row["period_key"][:10] for row in rows if row["period_key"] != "legacy"})
    selected = date.fromisoformat(start) if start else date.fromisoformat(keys[0]) if keys else date.today()
    if view not in ("day", "week", "all"):
        raise ValueError("Invalid attendance period")
    if view == "week":
        selected -= timedelta(days=selected.weekday())
    dates = [date.fromisoformat(key) for key in keys]
    if view != "all":
        dates = [selected + timedelta(days=n) for n in range(1 if view == "day" else 7)]
    columns = [{"key": day.isoformat(), "label": format_date(request.env, day)} for day in dates]
    grouped = {}
    for row in rows:
        grouped.setdefault((row["enrollment_id"], row["period_key"]), []).append(row)
    lines = []
    if collective:
        for person in people or []:
            lines.append(
                {
                    "label": person["name"],
                    "cells": [
                        attendance_cell(grouped.get((person["id"], day["key"] + "-" + half), []))
                        for day in columns
                        for half in ("am", "pm")
                    ],
                }
            )
    else:
        for day in columns:
            lines.append(
                {
                    "label": day["label"],
                    "cells": [
                        attendance_cell([row for row in rows if row["period_key"] == day["key"] + "-" + half])
                        for half in ("am", "pm")
                    ],
                }
            )
    counters = {"declare": 0, "pending": 0, "anomaly": 0}
    for line in lines:
        for cell in line["cells"]:
            counters["declare"] += any(
                r["elapsed"] and not r["validated"] and not r["has_source"] for r in cell["rows"]
            )
            counters["pending"] += any(not r["validated"] and r["has_source"] for r in cell["rows"])
            counters["anomaly"] += any(r["invalidated"] or r.get("anomaly") for r in cell["rows"])
    return {
        "columns": columns,
        "lines": lines,
        "collective": collective,
        "counters": counters,
        "start": selected.isoformat(),
        "view": view,
        "legacy": [row for row in rows if row["period_key"] == "legacy"],
    }


def hours_label(minutes):
    """3 h 30, 14 h: the reader counts in hours and minutes."""
    minutes = int(round(minutes or 0))
    hours, rest = divmod(minutes, 60)
    return "%s h %02d" % (hours, rest) if rest else "%s h" % hours


def attendance_grid(rows, people, *, start=None, view="week", confirm=False):
    """One line per participant, one column per half-day; the same grid for every role.

    ``confirm`` lets the viewer confirm the signed half-days of the sessions they control;
    everyone else reads the same states.
    """
    env = request.env
    if view not in ("week", "all"):
        raise ValueError("Invalid attendance period")
    rows = [row for row in rows if row["period_key"] != "legacy"]
    grouped = {}
    for row in rows:
        grouped.setdefault((row["enrollment_id"], row["period_key"]), []).append(row)
    days = sorted({row["period_key"][:10] for row in rows})
    first_day = date.fromisoformat(days[0]) if days else date.today()
    today = date.today().isoformat()
    # By default, the latest week already started: that is where signatures wait.
    selected = date.fromisoformat(start) if start else date.fromisoformat(
        max((d for d in days if d <= today), default=days[0] if days else today)
    )
    selected -= timedelta(days=selected.weekday())
    shown = days if view == "all" else [d for d in days if selected <= date.fromisoformat(d) < selected + timedelta(days=7)]
    modes = dict(env["training.session"]._fields["mode"]._description_selection(env))
    columns = []
    for day in shown:
        day_rows = [row for row in rows if row["period_key"][:10] == day]
        halves = [half for half in ("am", "pm") if any(row["period_key"].endswith(half) for row in day_rows)]
        columns.append(
            {
                "key": day,
                "label": format_date(env, date.fromisoformat(day), date_format="EEE d MMM"),
                "mode": " / ".join(dict.fromkeys(modes.get(row["session_mode"], "") for row in day_rows)),
                "halves": [
                    {"key": day + "-" + half, "label": env._("Morning") if half == "am" else env._("Afternoon")}
                    for half in halves
                ],
            }
        )

    def cell(enrollment_id, key):
        cell_rows = grouped.get((enrollment_id, key), [])
        data = attendance_cell(cell_rows)
        absent = bool(cell_rows) and all(row["absent"] for row in cell_rows)
        short = {
            "none": "—",
            "absent": env._("Absent"),
            "validated": env._("Present"),
            "partial": env._("Partial"),
            "invalidated": env._("Invalidated"),
            "anomaly": env._("Anomaly"),
            "future": env._("Upcoming"),
            "pending": env._("Absence declared")
            if absent
            else env._("Signed")
            if data["signatures"]
            else env._("Paper sheet received"),
            "paper": env._("Paper expected"),
            "declare": env._("To sign"),
        }[data["code"]]
        data.update(
            key=key,
            enrollment_id=enrollment_id,
            short=short,
            absent=absent,
            confirmable=confirm
            and data["code"] == "pending"
            and all(r["controlled"] and r["can_review"] and r["has_source"] and not r["validated"] for r in cell_rows),
        )
        return data

    lines, counters = [], {"pending": 0, "declare": 0, "anomaly": 0}
    for person in people:
        person_rows = [row for row in rows if row["enrollment_id"] == person["id"]]
        for key in {row["period_key"] for row in person_rows}:
            code = attendance_cell(grouped[(person["id"], key)])["code"]
            if code == "pending":
                counters["pending"] += 1
            elif code in ("declare", "paper"):
                counters["declare"] += 1
            elif code in ("anomaly", "invalidated"):
                counters["anomaly"] += 1
        lines.append(
            {
                "id": person["id"],
                "label": person["name"],
                "cells": [cell(person["id"], half["key"]) for column in columns for half in column["halves"]],
                "present": hours_label(sum(r["minutes"] for r in person_rows if r["validated"] and not r["absent"])),
                "planned": hours_label(sum(r["planned"] for r in person_rows)),
            }
        )
    weeks = sorted({(date.fromisoformat(d) - timedelta(days=date.fromisoformat(d).weekday())) for d in days})
    return {
        "columns": columns,
        "lines": lines,
        "counters": counters,
        "view": view,
        "start": selected.isoformat(),
        "week_label": env._("Week of %(day)s", day=format_date(env, selected, date_format="d MMMM")),
        "previous": max((w for w in weeks if w < selected), default=False),
        "next": min((w for w in weeks if w > selected), default=False),
        "first_day": first_day.isoformat(),
        "confirmable": sum(c["confirmable"] for line in lines for c in line["cells"]),
    }


def confirm_cells(rows, enrollment_id=None, key=None, signature_version=None):
    """Sign and confirm the participant's own declaration, for the sessions this trainer controls."""
    service = request.env["training.attendance.service"]
    done = 0
    for row in rows:
        if (
            row["period_key"] == "legacy"
            or not (row["controlled"] and row["can_review"] and row["has_source"] and not row["validated"])
            or (enrollment_id and row["enrollment_id"] != enrollment_id)
            or (key and row["period_key"] != key)
        ):
            continue
        session = request.env["training.session"].sudo().browse(row["session_id"])
        service._sign_review(
            session.id,
            row["enrollment_id"],
            0,
            0,
            signature_version=signature_version,
            absent=row["absent"],
            revision=row["revision"],
            period_key=row["period_key"],
            definition=service._definition(session),
            reason="",
        )
        done += 1
    return done


class AttendanceMatrixPortal(http.Controller):
    @http.route(
        "/my/training-dashboard/<int:delivery_id>/attendance",
        type="http",
        auth="user",
        website=True,
        methods=["GET", "POST"],
    )
    def matrix(self, delivery_id, **kwargs):
        error = False
        try:
            service = request.env["training.dashboard.service"]
            delivery = service._delivery(delivery_id)
            sessions = service._sessions(delivery)
            enrollments = delivery.enrollment_ids.filtered(lambda e: e.state == "confirmed").sorted(
                lambda e: e.participant_id.name or ""
            )
            rows = AttendancePortal()._all_rows(sessions, enrollments)
            if request.httprequest.method == "POST":
                try:
                    count = confirm_cells(
                        rows,
                        enrollment_id=int(kwargs["enrollment_id"]) if kwargs.get("enrollment_id") else None,
                        key=kwargs.get("period_key") or None,
                        signature_version=kwargs.get("signature_version"),
                    )
                    query = "confirmed=%s&view=%s&start=%s" % (count, kwargs.get("view", "week"), kwargs.get("start", ""))
                    return TrainingParticipantPortal._private(
                        request.redirect(f"/my/training-dashboard/{delivery.id}/attendance?{query}#attendance-grid")
                    )
                except ValidationError as exc:
                    error = str(exc)
                    rows = AttendancePortal()._all_rows(sessions, enrollments)
            signature = request.env["training.attendance.signature"]._current()
            grid = attendance_grid(
                rows,
                [{"id": e.id, "name": e.participant_id.name} for e in enrollments],
                start=kwargs.get("start") or None,
                view=kwargs.get("view", "week"),
                confirm=True,
            )
            controlled = sessions.filtered(lambda s: s._control_partner() == request.env.user.partner_id)
            return TrainingParticipantPortal._private(
                request.render(
                    "training_management.portal_attendance_grid",
                    {
                        "grid": grid,
                        "title": delivery.program_id.course_id.name or delivery.program_id.title or delivery.name,
                        "name": delivery.name,
                        "back_url": f"/my/training-dashboard/{delivery.id}",
                        "back_label": request.env._("My sessions"),
                        "grid_url": f"/my/training-dashboard/{delivery.id}/attendance",
                        "role": "trainer" if controlled else "reader",
                        "paper_sessions": [
                            {"name": s.name, "url": f"/my/training-sessions/{s.id}/attendance"} for s in controlled
                        ],
                        "signature_version": signature.version or 0,
                        "has_signature": bool(signature.drawing),
                        "error": error,
                        "confirmed": kwargs.get("confirmed"),
                    },
                )
            )
        except (AccessError, MissingError):
            raise request.not_found() from None
        except ValueError:
            return TrainingParticipantPortal._private(
                request.make_response(request.env._("Choose a valid date and attendance period."), status=400)
            )

    @http.route(
        "/my/company-trainings/<int:allocation_id>/attendance", type="http", auth="user", website=True, methods=["GET"]
    )
    def company_matrix(self, allocation_id, **kwargs):
        try:
            view = request.env["training.company.service"]
            allocation = view._allocation(allocation_id)
            employees = view._employees(allocation).sorted(lambda e: e.participant_id.name or "")
            delivery = allocation.delivery_id.sudo()
            rows = AttendancePortal()._all_rows(view._sessions_of(delivery), employees)
            grid = attendance_grid(
                rows,
                [{"id": e.id, "name": e.participant_id.name} for e in employees],
                start=kwargs.get("start") or None,
                view=kwargs.get("view", "week"),
            )
            return TrainingParticipantPortal._private(
                request.render(
                    "training_management.portal_attendance_grid",
                    {
                        "grid": grid,
                        "title": delivery.program_id.course_id.name or delivery.program_id.title or delivery.name,
                        "name": allocation.customer_id.commercial_partner_id.name,
                        "back_url": f"/my/company-trainings/{allocation.id}",
                        "back_label": request.env._("My company"),
                        "grid_url": f"/my/company-trainings/{allocation.id}/attendance",
                        "role": "company",
                        "paper_sessions": [],
                        "error": False,
                        "confirmed": False,
                    },
                )
            )
        except (AccessError, MissingError):
            raise request.not_found() from None
        except ValueError:
            return TrainingParticipantPortal._private(
                request.make_response(request.env._("Choose a valid date and attendance period."), status=400)
            )

    @http.route("/my/training-signature", type="http", auth="user", website=True, methods=["GET", "POST"])
    def personal_signature(self, **post):
        service = request.env["training.attendance.signature"]
        error = False
        try:
            if request.httprequest.method == "POST":
                try:
                    if post.get("accepted") != "yes":
                        raise ValidationError(request.env._("Confirm the personal use of this signature."))
                    if post.get("operation") not in ("save", "delete"):
                        raise ValidationError(request.env._("Choose a signature operation."))
                    drawing = post.get("drawing") if post.get("operation") == "save" else False
                    if post.get("operation") == "save" and not drawing:
                        raise ValidationError(request.env._("Draw or upload your personal signature."))
                    service._save_drawing(drawing, post.get("version"))
                    return TrainingParticipantPortal._private(request.redirect("/my/training-signature?saved=1"))
                except ValidationError as exc:
                    error = str(exc)
            signature = service._current()
            return TrainingParticipantPortal._private(
                request.render(
                    "training_management.portal_personal_signature",
                    {
                        "version": signature.version or 0,
                        "has_signature": bool(signature.drawing),
                        "error": error,
                        "saved": post.get("saved") == "1",
                    },
                )
            )
        except AccessError:
            raise request.not_found() from None

    @http.route(
        ["/my/training-signature/image", "/my/training-attendance-signature/<int:event_id>"],
        type="http",
        auth="user",
        methods=["GET"],
    )
    def signature_image(self, event_id=None, **kwargs):
        try:
            if event_id is None:
                data = request.env["training.attendance.signature"]._current().drawing
            else:
                event = request.env["training.attendance.event"].sudo().browse(event_id).exists()
                if not event:
                    raise AccessError(request.env._("This attendance signature is unavailable."))
                presence = event.attendance_id
                if presence.enrollment_id.user_id == request.env.user:
                    request.env["training.learning.service"]._enrollment(presence.enrollment_id.id)
                else:
                    service = request.env["training.dashboard.service"]
                    delivery = service._delivery(presence.session_id.delivery_id.id)
                    if presence.session_id not in service._sessions(delivery):
                        raise AccessError(request.env._("This attendance signature is unavailable."))
                data = event.signature
            if not data:
                raise AccessError(request.env._("This attendance signature is unavailable."))
            response = request.make_response(
                bytes(data),
                headers=[
                    ("Content-Type", "image/png"),
                    ("X-Content-Type-Options", "nosniff"),
                    ("Content-Disposition", 'inline; filename="signature.png"'),
                ],
            )
            return TrainingParticipantPortal._private(response)
        except (AccessError, MissingError):
            raise request.not_found() from None
