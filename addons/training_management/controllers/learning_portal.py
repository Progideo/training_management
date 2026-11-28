"""Native authenticated forms; no general portal ORM rights or second frontend."""

from uuid import uuid4

from odoo import http
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.http import request
from odoo.tools.misc import format_datetime

from .courses_page import TrainingCoursesMixin
from .material_portal import TrainingParticipantPortal
from ..models.training_learning_service import MAX_LEARNING_UPLOAD_SIZE


def learning_values(enrollment, dt_format="medium"):
    service = request.env["training.learning.service"]
    rows = service._rows(enrollment)
    for row in rows:
        row["key"] = str(uuid4())
        row["deadline"] = (
            format_datetime(
                request.env,
                row["deadline"],
                tz=request.env.user.tz or enrollment.delivery_id.timezone,
                dt_format="short",
            )
            if row["deadline"]
            else False
        )
    required = [r for r in rows if not r["optional"]]
    entries = service._entries(enrollment)
    rows_by_id = {row["id"]: row for row in rows}
    for entry in entries:
        activity = rows_by_id.get(entry["activity_id"])
        entry["review_activity"] = (
            activity
            if activity and entry["kind"] == "submission" and activity["latest_submission"] == entry["id"]
            else False
        )
        entry["key"] = str(uuid4())
        entry["parent_date"] = (
            format_datetime(
                request.env,
                entry["parent_date"],
                tz=request.env.user.tz or enrollment.delivery_id.timezone,
                dt_format="short",
            )
            if entry["parent_date"]
            else False
        )
        entry["date"] = format_datetime(
            request.env, entry["date"], tz=request.env.user.tz or enrollment.delivery_id.timezone, dt_format=dt_format
        )
    return {
        "id": enrollment.id,
        "has_tutor": bool(enrollment.learning_tutor_id or enrollment.delivery_id.learning_tutor_id),
        "activities": rows,
        "entries": list(reversed(entries)),
        "required": len(required),
        "complete": sum(r["complete"] for r in required),
        "key": str(uuid4()),
        "error": False,
        "draft": "",
        "draft_ratings": {},
        "draft_activity": False,
        "draft_kind": False,
    }


def tutor_overview(learning):
    """What waits for the tutor: submissions to correct and questions without answer."""
    answered = {entry["parent"] for entry in learning["entries"] if entry["kind"] == "answer"}
    return {
        "to_review": [
            entry
            for entry in learning["entries"]
            if entry["review_activity"] and entry["review_activity"]["state"] == "submitted"
        ],
        "questions": [
            entry for entry in learning["entries"] if entry["kind"] == "question" and entry["id"] not in answered
        ],
    }


class LearningPortal(http.Controller):
    @http.route(
        ["/my/training-tutoring", "/my/training-tutoring/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
        methods=["GET"],
    )
    def tutoring(self, page=1, **kwargs):
        # « My courses » lists each participant followed in its « I am tutoring » block.
        return request.redirect("/my/trainings#courses_tutoring", code=303)

    @http.route("/my/training-tutoring/<int:enrollment_id>", type="http", auth="user", website=True, methods=["GET"])
    def tutoring_detail(self, enrollment_id, **kwargs):
        try:
            enrollment = request.env["training.learning.service"]._enrollment(enrollment_id, tutor=True)
        except (AccessError, MissingError):
            raise request.not_found() from None
        learning = learning_values(enrollment, dt_format="d MMM, HH:mm")
        return TrainingParticipantPortal._private(
            request.render(
                "training_management.portal_learning_tutor",
                dict(
                    tutor_overview(learning),
                    participant=enrollment.participant_id.name,
                    name=enrollment.delivery_id.name,
                    training_title=TrainingCoursesMixin._delivery_title(enrollment.delivery_id),
                    learning=learning,
                    is_tutor=True,
                ),
            )
        )

    @http.route("/my/trainings/<int:enrollment_id>/learning", type="http", auth="user", website=True, methods=["POST"])
    def participant_post(self, enrollment_id, **values):
        return self._post(enrollment_id, values, tutor=False)

    @http.route("/my/trainings/<int:enrollment_id>/learning", type="http", auth="user", website=True, methods=["GET"])
    def participant_get(self, enrollment_id, **values):
        # #71: the address of a sent form, opened again, leads back to the training page.
        return request.redirect(f"/my/trainings/{enrollment_id}#learning-submissions", code=303)

    @http.route(
        "/my/training-tutoring/<int:enrollment_id>/learning", type="http", auth="user", website=True, methods=["POST"]
    )
    def tutor_post(self, enrollment_id, **values):
        return self._post(enrollment_id, values, tutor=True)

    def _post(self, enrollment_id, values, *, tutor):
        service = request.env["training.learning.service"]
        kind = values.get("kind")
        allowed = ("correction", "answer") if tutor else ("declaration", "submission", "question")
        if kind not in allowed:
            raise request.not_found()
        try:
            service._enrollment(enrollment_id, tutor=tutor)
            activity_id = int(values.get("activity_id") or 0)
            parent_id = int(values.get("parent_id") or 0)
            revision = int(values.get("revision") or 0)
            if min(activity_id, parent_id, revision) < 0:
                raise ValueError()
        except (AccessError, MissingError, ValueError, TypeError):
            raise request.not_found() from None
        body = values.get("body", "")
        uploaded = request.httprequest.files.get("file")
        try:
            if kind == "declaration":
                service._declare(enrollment_id, activity_id)
            else:
                entry = service._post(
                    enrollment_id,
                    kind,
                    activity_id=activity_id or False,
                    parent_id=parent_id or False,
                    revision=revision,
                    body=body,
                    request_key=values.get("request_key", ""),
                    decision=values.get("decision", False),
                    project_ratings={
                        k.removeprefix("project_rating_"): v
                        for k, v in values.items()
                        if k.startswith("project_rating_")
                    }
                    or None,
                    # Read one extra byte to detect oversize files without loading the rest.
                    data=uploaded.read(MAX_LEARNING_UPLOAD_SIZE + 1) if uploaded else b"",
                    filename=uploaded.filename if uploaded else "",
                )
        except (AccessError, MissingError):
            raise request.not_found() from None
        except ValidationError as error:
            response = (
                self.tutoring_detail(enrollment_id) if tutor else TrainingParticipantPortal().training(enrollment_id)
            )
            response.qcontext["learning"].update(
                error=str(error),
                draft=body,
                draft_activity=activity_id,
                draft_kind=kind,
                draft_ratings={
                    k.removeprefix("project_rating_"): v for k, v in values.items() if k.startswith("project_rating_")
                },
            )
            response.status_code = 400
            return response
        path = "/my/training-tutoring/%s" if tutor else "/my/trainings/%s"
        target = path % enrollment_id
        if kind == "submission":
            target += "#learning-activity-%s" % activity_id
        elif kind == "correction":
            target += "#learning-entry-%s" % entry.id
        return request.redirect(target, code=303)
