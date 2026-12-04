"""Plain authorized values only; no portal ORM access to evaluation evidence."""

from odoo import fields, http
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.http import request

from odoo.tools.misc import format_datetime

from .courses_page import TrainingCoursesMixin
from .material_portal import TrainingParticipantPortal
from .portal_utils import local_deadline, portal_datetime


class EvaluationPortal(http.Controller):
    @http.route(
        ["/my/training-evaluations", "/my/training-evaluations/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
        methods=["GET"],
    )
    def evaluations(self, page=1, **kwargs):
        # Each training lists its own evaluations: the former list leads to « My courses ».
        return request.redirect("/my/trainings", code=303)

    @http.route(
        "/my/training-evaluations/<int:assignment_id>", type="http", auth="user", website=True, methods=["GET", "POST"]
    )
    def evaluation(self, assignment_id, **post):
        service = request.env["training.evaluation.service"]
        try:
            row = service._assignment(assignment_id)
            error = False
            operation = None
            if request.httprequest.method == "POST":
                try:
                    with request.env.cr.savepoint():
                        operation = post.get("operation")
                        if post.get("ajax") and operation != "save":
                            raise ValidationError(request.env._("Choose an evaluation action."))
                        if operation == "start":
                            service._participant_attempt(row.id, int(post["attempt_number"]))
                            service._start(row.id)
                        elif operation == "validate":
                            service._validate(
                                row.id,
                                revision=int(post["revision"]),
                                score=float(post["score"]) if post.get("score") else None,
                                conclusion=post.get("conclusion"),
                                reason=post.get("reason"),
                                verdict=post.get("verdict"),
                                marks={
                                    key[5:]: float(value) if value != "" else None
                                    for key, value in post.items()
                                    if key.startswith("mark_") and key[5:].isdigit()
                                },
                            )
                        elif operation == "reopen":
                            service._reopen(
                                row.id,
                                revision=int(post["revision"]),
                                reason=post.get("reason"),
                                due_at=local_deadline(post.get("due_at_local"), request.env.user.tz or "UTC")
                                if "due_at_local" in post
                                else post.get("due_at"),
                            )
                        elif operation in ("save", "submit"):
                            service._portal_answers(
                                row.id,
                                {
                                    key: request.httprequest.form.getlist(key)
                                    for key in request.httprequest.form
                                    if key.startswith("q_")
                                },
                                attempt_number=int(post["attempt_number"]),
                                submit=operation == "submit",
                            )
                        else:
                            raise ValidationError(request.env._("Choose an evaluation action."))
                except ValidationError as exc:
                    error = str(exc)
                except (ValueError, KeyError):
                    error = request.env._("Check the entered values and try again.")
                if post.get("ajax"):
                    # Saved one answer at a time while answering, as in a mock exam.
                    return TrainingParticipantPortal._private(
                        request.make_json_response({"ok": not error, "error": error or False})
                    )
                row = service._assignment(assignment_id)
            else:
                service._mark_read(row)
            values = service._portal_values(row)
            values["error"] = error
            values["form_values"] = {}
            values["message"] = False
            if error:
                # Restore only the authorized current form, never another attempt.
                if (
                    operation in ("save", "submit")
                    and values["own"]
                    and not values["submitted"]
                    and post.get("attempt_number") == str(values["attempt_number"])
                ):
                    for question in values["questions"]:
                        answers = request.httprequest.form.getlist("q_%s" % question["id"])
                        for choice in question["choices"]:
                            choice["selected"] = str(choice["id"]) in answers
                        question["text"] = (answers[0] if answers else "")[:20000]
                if (
                    (operation == "validate" and values["can_evaluate"])
                    or (operation == "reopen" and values["can_reopen"])
                ) and post.get("revision") == str(values["revision"]):
                    values["form_values"] = {
                        key: post.get(key, "")
                        for key in ("score", "conclusion", "verdict", "reason", "due_at", "due_at_local")
                    }
                    for item in values["grading"]:
                        if not item["auto"]:
                            given = post.get("mark_%s" % item["id"], "")
                            item["points"] = given if given != "" else None
            else:
                values["message"] = {
                    "start": request.env._("Evaluation started."),
                    "save": request.env._("Answers saved."),
                    "submit": request.env._("Answers submitted.")
                    if values["validated"]
                    else request.env._("Answers submitted for pedagogical validation."),
                    "validate": request.env._("Evaluation result validated."),
                    "reopen": request.env._("A new attempt has been authorized."),
                }.get(operation)
                if operation in ("save", "submit") and values["submitted"] and values["due"] <= fields.Datetime.now():
                    values["message"] = request.env._(
                        "The deadline has passed. Only previously saved answers were submitted."
                    )
            values["timezone"] = request.env.user.tz or "UTC"
            values["deadline"] = format_datetime(
                request.env, values["due"], tz=values["timezone"], dt_format="EEE d MMM, HH:mm"
            )
            values.update(self._evaluation_context(row, values["own"]))
            if values["own"]:
                # The participant reads the evaluation's name, not the assignment's (which repeats theirs).
                values["name"] = row.sudo().evaluation_id.name or values["name"]
            values["due"] = portal_datetime(values["due"])
            if values["conclusion_date"]:
                values["conclusion_date"] = format_datetime(
                    request.env, values["conclusion_date"], tz=values["timezone"], dt_format="d MMM y"
                )
            for item in values["history"]:
                item["date"] = format_datetime(request.env, item["date"], tz=values["timezone"], dt_format="d MMM y")
            return TrainingParticipantPortal._private(request.render("training_management.portal_evaluation", values))
        except (AccessError, MissingError):
            raise request.not_found() from None

    @staticmethod
    def _evaluation_context(row, own):
        """Training the evaluation belongs to, for the breadcrumb and the way back."""
        row = row.sudo()
        delivery = row.delivery_id
        title = TrainingCoursesMixin._delivery_title(delivery) if delivery else row.name
        if own:
            url = "/my/trainings/%s#training-evaluations" % row.enrollment_id.id
        else:
            url = "/my/training-dashboard/%s" % delivery.id if delivery else "/my/trainings"
        return {"training_title": title, "training_url": url}
