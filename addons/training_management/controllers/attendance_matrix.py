"""Read-only attendance matrix and private, freshly authorized signature images."""

from datetime import date, timedelta

from odoo import fields, http
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.http import request
from odoo.tools.misc import format_date, format_datetime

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
    elif all(row["has_source"] for row in rows):
        code, label = "pending", request.env._("Declaration recorded — review expected")
    elif not all(row.get("started", row["elapsed"]) for row in rows):
        code, label = "future", request.env._("Upcoming")
    elif not all(row["elapsed"] for row in rows) and not any(row["mode"] == "paper" for row in rows):
        code, label = "declare", request.env._("To sign")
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


def attendance_grid(rows, people, *, confirm=False):
    """One line per participant, one column per half-day; the same grid for every role.

    ``confirm`` lets the viewer confirm the signed half-days of the sessions they control;
    everyone else reads the same states.
    """
    env = request.env
    rows = [row for row in rows if row["period_key"] != "legacy"]
    grouped = {}
    for row in rows:
        grouped.setdefault((row["enrollment_id"], row["period_key"]), []).append(row)
    # A training lasts a few days: every worked day is shown, whatever the weeks.
    shown = sorted({row["period_key"][:10] for row in rows})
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
        # A half-day nobody signed: the trainer settles it in online collection; in
        # paper or mixed collection, the paper sheet entered after the training does.
        on_paper = data["code"] in ("declare", "paper") and any(r["mode"] in ("paper", "mixed") for r in cell_rows)
        unsigned = data["code"] == "declare" and not on_paper
        if on_paper:
            short = env._("On paper sheet")
        elif unsigned and all(r["elapsed"] for r in cell_rows):
            short = env._("Not signed")
        controls = bool(cell_rows) and all(r["controlled"] and r["can_review"] for r in cell_rows)
        data.update(
            paper=bool(cell_rows) and all(r.get("paper_source") for r in cell_rows),
            key=key,
            enrollment_id=enrollment_id,
            short=short,
            absent=absent,
            on_paper=on_paper,
            # Offered as an absence when the sheet is signed: half-day over, nobody signed.
            unsigned=confirm and controls and unsigned and all(r["elapsed"] for r in cell_rows),
            can_absent=confirm and controls and unsigned,
            can_invalidate=confirm and controls and any(r["can_invalidate"] for r in cell_rows),
            noted=data["code"] == "absent" and not data["signatures"] and not any(r["has_source"] for r in cell_rows),
            history=[
                dict(event, session=row["name"] if len(cell_rows) > 1 else "")
                for row in cell_rows
                for event in row["history"]
            ],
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
    halves = {half["key"]: (column["label"], half["label"]) for column in columns for half in column["halves"]}
    unsigned = [
        {
            "name": "absent-%s-%s" % (cell["enrollment_id"], cell["key"]),
            "label": "%s · %s, %s" % (line["label"], *halves[cell["key"]]),
        }
        for line in lines
        for cell in line["cells"]
        if cell["unsigned"]
    ]
    return {
        "columns": columns,
        "lines": lines,
        "counters": counters,
        "confirmable": sum(c["confirmable"] for line in lines for c in line["cells"]),
        "unsigned": unsigned,
    }


def cell_rows(rows, enrollment_id, key):
    return [r for r in rows if r["enrollment_id"] == enrollment_id and r["period_key"] == key and key != "legacy"]


def note_absences(rows, marks, drawing=None):
    """Record as absent the half-days nobody signed, for the sessions this trainer controls.

    With ``drawing`` (signature of the sheet) the absence carries it; from a cell's
    panel it is recorded alone, like an absence noted on a paper register.
    """
    service = request.env["training.attendance.service"]
    done = set()  # #111: half-days, whatever the number of sessions they span
    for enrollment_id, key in marks:
        for row in cell_rows(rows, enrollment_id, key):
            if not (row["controlled"] and row["can_review"]) or row["has_source"] or row["validated"]:
                continue
            if row["mode"] != "electronic":
                continue  # paper or mixed collection: the paper sheet settles it
            session = request.env["training.session"].sudo().browse(row["session_id"])
            options = {
                "absent": True,
                "revision": row["revision"],
                "period_key": key,
                "definition": service._definition(session),
                "reason": "",
            }
            if drawing is None:
                service._review(session.id, enrollment_id, 0, 0, **options)
            else:
                service._sign_review(session.id, enrollment_id, 0, 0, drawing=drawing, **options)
            done.add((enrollment_id, key))
    return len(done)


def invalidate_cell(rows, enrollment_id, key, reason):
    service = request.env["training.attendance.service"]
    done = 0
    for row in cell_rows(rows, enrollment_id, key):
        if not (row["controlled"] and row["can_review"] and row["can_invalidate"]):
            continue
        session = request.env["training.session"].sudo().browse(row["session_id"])
        service._invalidate(
            session.id,
            enrollment_id,
            reason=reason,
            revision=row["revision"],
            definition=service._definition(session),
            period_key=key,
        )
        done += 1
    if not done:
        raise ValidationError(request.env._("There is no declaration to invalidate."))
    return done


def confirm_cells(rows, enrollment_id=None, key=None, signature_version=None, drawing=None):
    """Sign and confirm the participant's own declaration, for the sessions this trainer controls."""
    service = request.env["training.attendance.service"]
    done = set()  # #111: half-days, whatever the number of sessions they span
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
            drawing=drawing,
            absent=row["absent"],
            revision=row["revision"],
            period_key=row["period_key"],
            definition=service._definition(session),
            reason="",
        )
        done.add((row["enrollment_id"], row["period_key"]))
    return len(done)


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
            controlled = sessions.filtered(lambda s: s._control_partner() == request.env.user.partner_id)
            sheet_opens = self._sheet_opens(controlled)
            if request.httprequest.method == "POST":
                try:
                    url = f"/my/training-dashboard/{delivery.id}/attendance"
                    operation = kwargs.get("operation") or "sheet"
                    if operation in ("absent", "invalidate"):
                        # From a cell's panel: the trainer settles one half-day of a session he controls.
                        enrollment_id, key = int(kwargs.get("enrollment_id") or 0), kwargs.get("period_key") or ""
                        if operation == "absent":
                            if not note_absences(rows, [(enrollment_id, key)]):
                                raise ValidationError(request.env._("This half-day cannot be noted absent."))
                        else:
                            invalidate_cell(rows, enrollment_id, key, kwargs.get("reason") or "")
                        return TrainingParticipantPortal._private(request.redirect(f"{url}?saved=1#attendance-grid"))
                    # The trainer signs the attendance sheet once, from the last half-day on:
                    # a fresh signature confirming every half-day signed so far, and noting
                    # absent the half-days nobody signed that he left ticked.
                    if kwargs.get("accepted") != "yes":
                        raise ValidationError(request.env._("Certify the attendance shown to sign the sheet."))
                    if not sheet_opens or fields.Datetime.now() < sheet_opens:
                        raise ValidationError(request.env._("Sign the attendance sheet from the last half-day on."))
                    drawing = kwargs.get("drawing") or ""
                    request.env["training.attendance.service"]._fresh_snapshot(drawing)
                    marks = []
                    for name in kwargs:
                        if name.startswith("absent-"):
                            enrollment_id, key = name[len("absent-") :].split("-", 1)
                            marks.append((int(enrollment_id), key))
                    count = confirm_cells(rows, drawing=drawing)
                    count += note_absences(rows, marks, drawing=drawing)
                    return TrainingParticipantPortal._private(
                        request.redirect(f"{url}?confirmed={count}#attendance-grid")
                    )
                except ValidationError as exc:
                    error = str(exc)
                    rows = AttendancePortal()._all_rows(sessions, enrollments)
            signature = request.env["training.attendance.signature"]._current()
            grid = attendance_grid(
                rows,
                [{"id": e.id, "name": e.participant_id.name} for e in enrollments],
                confirm=True,
            )
            attendance = request.env["training.attendance.service"]
            paper_sessions = attendance._paper_sessions(delivery)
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
                        "paper_url": f"/my/training-dashboard/{delivery.id}/attendance/paper"
                        if any(
                            r["session_id"] in paper_sessions.ids and r["period_key"] != "legacy" and not r["history"]
                            for r in AttendancePortal()._all_rows(paper_sessions, enrollments)
                        )
                        else False,
                        "paper_open": attendance._paper_open(paper_sessions),
                        "sheet_open": bool(sheet_opens) and fields.Datetime.now() >= sheet_opens,
                        "sheet_opens": format_datetime(
                            request.env, sheet_opens, tz=delivery.timezone or "UTC", dt_format="EEE d MMM, HH:mm"
                        )
                        if sheet_opens
                        else "",
                        "signature_version": signature.version or 0,
                        "has_signature": bool(signature.drawing),
                        "error": error,
                        "confirmed": kwargs.get("confirmed"),
                        "paper_done": kwargs.get("paper"),
                        "saved": kwargs.get("saved"),
                        "collection": dict(delivery._fields["attendance_mode"]._description_selection(request.env)).get(
                            delivery.attendance_mode, ""
                        ),
                    },
                )
            )
        except (AccessError, MissingError):
            raise request.not_found() from None
        except ValueError:
            return TrainingParticipantPortal._private(
                request.make_response(request.env._("Choose a valid date and attendance period."), status=400)
            )

    @staticmethod
    def _sheet_opens(sessions):
        """Start of the last half-day of the sessions this trainer leads."""
        service = request.env["training.attendance.service"]
        starts = [p["start"] for s in sessions.filtered(lambda s: s.start_at and s.end_at) for p in service._periods(s)]
        return max(starts) if starts else False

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
                        "paper_url": False,
                        "error": False,
                        "confirmed": False,
                        "paper_done": False,
                        "paper_open": False,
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
        "/my/training-dashboard/<int:delivery_id>/attendance/paper",
        type="http",
        auth="user",
        website=True,
        methods=["GET", "POST"],
    )
    def paper_sheet(self, delivery_id, **post):
        """Enter the signed paper sheet once, after the training: scan attached once, absences unticked."""
        error = False
        try:
            dashboard = request.env["training.dashboard.service"]
            attendance = request.env["training.attendance.service"]
            delivery = dashboard._delivery(delivery_id)
            sessions = attendance._paper_sessions(delivery)
            if not sessions:
                raise AccessError(request.env._("This attendance record is unavailable."))
            enrollments = delivery.enrollment_ids.filtered(lambda e: e.state == "confirmed").sorted(
                lambda e: e.participant_id.name or ""
            )
            rows = AttendancePortal()._all_rows(sessions, enrollments)
            open_rows = [r for r in rows if r["period_key"] != "legacy" and r["elapsed"] and not r["history"]]
            if request.httprequest.method == "POST":
                try:
                    upload = request.httprequest.files.get("sheet")
                    marks = {
                        (r["session_id"], r["enrollment_id"], r["period_key"]): f"present-{r['anchor']}" not in post
                        for r in open_rows
                    }
                    count = attendance._record_paper_sheet(
                        delivery.id, marks, upload.read() if upload else b"", upload.filename if upload else ""
                    )
                    return TrainingParticipantPortal._private(
                        request.redirect(
                            f"/my/training-dashboard/{delivery.id}/attendance?paper={count}#attendance-grid"
                        )
                    )
                except ValidationError as exc:
                    error = str(exc)
            grid = attendance_grid(rows, [{"id": e.id, "name": e.participant_id.name} for e in enrollments])
            anchors = {(r["enrollment_id"], r["period_key"]): r["anchor"] for r in open_rows}
            for line in grid["lines"]:
                for cell in line["cells"]:
                    cell["anchor"] = anchors.get((line["id"], cell["key"]))
            return TrainingParticipantPortal._private(
                request.render(
                    "training_management.portal_attendance_paper",
                    {
                        "grid": grid,
                        "title": delivery.program_id.course_id.name or delivery.program_id.title or delivery.name,
                        "name": delivery.name,
                        "grid_url": f"/my/training-dashboard/{delivery.id}/attendance",
                        "paper_url": f"/my/training-dashboard/{delivery.id}/attendance/paper",
                        "open": attendance._paper_open(sessions),
                        "count": len(open_rows),
                        "error": error,
                    },
                )
            )
        except (AccessError, MissingError):
            raise request.not_found() from None

    @http.route("/my/training-signature", type="http", auth="user", website=True, methods=["GET"])
    def personal_signature(self, **kwargs):
        # A new signature is drawn at each signing: no saved signature page any more.
        return TrainingParticipantPortal._private(request.redirect("/my"))

    @http.route(
        "/my/training-attendance-signature/<int:event_id>",
        type="http",
        auth="user",
        methods=["GET"],
    )
    def signature_image(self, event_id, **kwargs):
        try:
            event = request.env["training.attendance.event"].sudo().browse(event_id).exists()
            if not event:
                raise AccessError(request.env._("This attendance signature is unavailable."))
            presence = event.attendance_id
            if presence.enrollment_id.user_id == request.env.user:
                request.env["training.learning.service"]._enrollment(presence.enrollment_id.id)
            else:
                try:
                    service = request.env["training.dashboard.service"]
                    delivery = service._delivery(presence.session_id.delivery_id.id)
                    if presence.session_id not in service._sessions(delivery):
                        raise AccessError(request.env._("This attendance signature is unavailable."))
                except AccessError:
                    # A client representative sees the signatures of the employees of an authorized allocation.
                    company = request.env["training.company.service"]
                    allocation = presence.enrollment_id.sudo().allocation_id
                    if not allocation or presence.enrollment_id not in company._employees(
                        company._allocation(allocation.id)
                    ):
                        raise AccessError(request.env._("This attendance signature is unavailable.")) from None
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
