"""Shared passation; adapters authorize context before any privileged native operation."""

from datetime import timedelta
import math
from psycopg2.errors import UniqueViolation
from odoo import api, fields, models
from odoo.exceptions import AccessError, ConcurrencyError, LockError, ValidationError
from odoo.fields import Domain
from odoo.tools import SQL
from odoo.tools.misc import formatLang, format_datetime


class ExamService(models.AbstractModel):
    _name = "training.mock.exam.service"
    _description = "Shared Private Native Exam Engine"

    @api.private
    def _attempt(self, attempt_id, *, mutate=False):
        raise AccessError(self.env._("An authorized learner context is required."))

    @api.private
    def _start_native(self, exam, context_key, values, *, legacy_domain=None):
        # Private extension point: the adapter has checked and locked its grant.
        user = self.env.user
        if (
            not user.active
            or user._is_public()
            or not isinstance(context_key, str)
            or not context_key.strip()
            or len(context_key) > 200
        ):
            raise AccessError(self.env._("An authorized learner context is required."))
        if not exam:
            raise ValidationError(self.env._("No published mock exam is assigned."))
        exam.ensure_one()
        if exam.training_course_id and exam.mock_company_id not in user.company_ids:
            raise AccessError(self.env._("This exam belongs to another company."))
        if (
            not exam.active
            or exam.training_state != "published"
            or not exam._mock_definition_allowed()
            or not math.isfinite(exam.time_limit)
            or exam.time_limit <= 0
        ):
            raise ValidationError(self.env._("No published mock exam is assigned."))
        family = exam.training_origin_id or exam
        # Editorial changes stay exclusive; learners of different contexts may
        # start in parallel. The scoped unique index serializes each learner.
        if not self.env.execute_query(
            SQL("SELECT id FROM survey_survey WHERE id = %s FOR SHARE SKIP LOCKED", family.id)
        ):
            raise LockError(self.env._("Cannot grab a lock on records"))
        scope = Domain("mock_context_key", "=", context_key)
        if legacy_domain is not None:
            scope |= Domain(legacy_domain)
        attempts = self.env["survey.user_input"].sudo().with_context({})  # pylint: disable=context-overridden  # strip all RPC defaults at the factory boundary
        active = attempts.search(
            list(
                scope
                & Domain("training_family_id", "=", family.id)
                & Domain("partner_id", "=", user.partner_id.id)
                & Domain("state", "!=", "done")
            ),
            limit=1,
        )
        if active:
            active._mock_close_if_expired()
            if active.state != "done":
                return active
            active.flush_recordset(["state"])
        now = fields.Datetime.now()
        try:
            with self.env.cr.savepoint():
                return attempts._training_create(
                    {
                        **values,
                        "survey_id": exam.id,
                        "partner_id": user.partner_id.id,
                        "mock_context_key": context_key,
                        "mock_company_id": exam.mock_company_id.id,
                        "training_family_id": family.id,
                        "start_datetime": now,
                        "state": "in_progress",
                        "deadline": now + timedelta(minutes=exam.time_limit),
                        "predefined_question_ids": [(6, 0, exam.question_ids.ids)],
                    }
                )
        except UniqueViolation as error:
            if error.diag.constraint_name != "survey_user_input_mock_context_active":
                raise
            # A different request committed after this repeatable-read snapshot.
            # The native retry layer opens a fresh transaction and resumes it.
            raise ConcurrencyError("Concurrent launch in the same exam context") from error

    @api.private
    def _save(self, attempt_id, question_id, choices, marked):
        attempt = self._attempt(attempt_id, mutate=True)
        # Expiration is persisted in this successful response, never rolled back
        # by throwing a late-answer exception after closing the attempt.
        if attempt.state == "done":
            return {"done": True}
        question = attempt.predefined_question_ids.filtered(lambda q: q.id == question_id)
        if (
            not question
            or type(question_id) is not int
            or not isinstance(choices, list)
            or any(type(choice) is not int for choice in choices)
            or type(marked) is not bool
            or len(choices) != len(set(choices))
            or not set(choices) <= set(question.suggested_answer_ids.ids)
        ):
            raise ValidationError(self.env._("Choose answers from this question."))
        if question.question_type == "simple_choice" and len(choices) > 1:
            raise ValidationError(self.env._("Choose one answer for a QCU question."))
        if question.training_interaction:
            selected = question.suggested_answer_ids.filtered(lambda answer: answer.id in choices)
            if len(set(selected.mapped("training_row_key"))) != len(selected) or len(
                set(selected.mapped("training_option_key"))
            ) != len(selected):
                raise ValidationError(self.env._("Assign each item at most once; leave unanswered rows empty."))
        attempt._save_lines(question, choices)
        attempt.user_input_line_ids.filtered(lambda line: line.question_id == question)._compute_answer_score()
        review = attempt.training_review_ids | question if marked else attempt.training_review_ids - question
        attempt._training_store({"training_review_ids": [(6, 0, review.ids)]})
        return {"saved": True}

    @api.private
    def _submit(self, attempt_id):
        attempt = self._attempt(attempt_id, mutate=True)
        if attempt.state != "done":
            attempt._training_finish()
        return {"done": True}

    @api.private
    def _result(self, attempt):
        attempt = self._attempt(attempt.id)
        if attempt.state != "done":
            raise AccessError(self.env._("Correction is available only after submission."))
        rows = attempt._training_scores()
        latest = self._result_adjustments(attempt)[:1]
        themes = {p.title: {"points": 0, "maximum": 0} for p in attempt.survey_id.page_ids}
        result = []
        for row in rows:
            question = row["question"]
            points = latest.points_by_question[str(question.id)] if latest else row["points"]
            theme = question.training_theme or question.page_id.title or self.env._("Unclassified")
            url = self._result_material(question)
            result.append(
                {
                    "title": question.title,
                    "selected": row["selected"].mapped("value_label"),
                    "correct": row["correct"].mapped("value_label"),
                    "images": self._result_images(attempt, question),
                    "explanation": question.training_explanation,
                    "points": points,
                    "original_points": row["points"],
                    "maximum": row["maximum"],
                    "url": url,
                    "theme": theme,
                    "right": bool(row["maximum"]) and points >= row["maximum"],
                    "partial": 0 < points < row["maximum"],
                    "label": self._points_label(points),
                    "maximum_label": self._points_label(row["maximum"]),
                }
            )
            totals = themes.setdefault(theme, {"points": 0, "maximum": 0})
            totals["points"] += points
            totals["maximum"] += row["maximum"]
        maximum = sum(r["maximum"] for r in result)
        obtained = sum(r["points"] for r in result)
        percentage = 100 * obtained / maximum if maximum else None
        for totals in themes.values():
            totals["label"] = self._points_label(totals["points"])
            totals["maximum_label"] = self._points_label(totals["maximum"])
        data = {
            "questions": result,
            "points_label": self._points_label(obtained),
            "maximum_label": self._points_label(maximum),
            "themes": themes,
            "points": obtained,
            "maximum": maximum,
            "percentage": percentage,
            "success": percentage is not None and percentage >= attempt.survey_id.scoring_success_min,
            "original_percentage": attempt.scoring_percentage,
            "revisions": [
                {
                    "reason": r.reason,
                    "date": format_datetime(
                        self.env, r.revised_at or r.create_date, tz=self.env.user.tz or "UTC", dt_format="short"
                    ),
                }
                for r in self._result_adjustments(attempt)
            ],
        }
        data["review"] = self._review(data)
        return data

    @api.private
    def _points_label(self, value):
        """Points as the learner reads them: 2, 0,5 or 0,67 (partial credit)."""
        value = round(value or 0, 2)
        digits = 0 if value == int(value) else 1 if round(value, 1) == value else 2
        return formatLang(self.env, value, digits=digits)

    @api.private
    def _result_adjustments(self, attempt):
        return self.env["training.exam.revision"].sudo().search([("attempt_id", "=", attempt.id)], order="id desc")

    @api.private
    def _result_material(self, question):
        return False

    @api.private
    def _result_images(self, attempt, question):
        return []

    @api.private
    def _obligation_status(self, exam, context_key, partner_id, obligation, *, legacy_domain=None, attempt_domain=None):
        """Scalar evidence only; the adapter resolves and authorizes its frozen grant."""
        if obligation not in ("optional", "complete", "pass"):
            raise ValidationError(self.env._("Choose a valid exam obligation."))
        scope = Domain("mock_context_key", "=", context_key)
        if legacy_domain is not None:
            scope |= Domain(legacy_domain)
        # Context adapters may exclude interrupted evidence, but this conjunctive
        # filter can never widen the authorized person/version/context scope.
        if attempt_domain is not None:
            scope &= Domain(attempt_domain)
        attempts = (
            self.env["survey.user_input"]
            .sudo()
            .search(
                list(
                    scope
                    & Domain("survey_id", "=", exam.id)
                    & Domain("partner_id", "=", partner_id)
                    & Domain("state", "=", "done")
                )
            )
        )
        scores = []
        for attempt in attempts:
            rows = attempt._training_scores()
            latest = self._result_adjustments(attempt)[:1]
            maximum = sum(row["maximum"] for row in rows)
            if maximum:
                points = sum(
                    latest.points_by_question[str(row["question"].id)] if latest else row["points"] for row in rows
                )
                scores.append(100 * points / maximum)
        best = max(scores, default=None)
        succeeded = best is not None and best >= exam.scoring_success_min
        return {
            "required": obligation != "optional",
            "complete": bool(attempts),
            "success": succeeded,
            "satisfied": succeeded if obligation == "pass" else bool(attempts),
            "score": best,
        }


class ExamOverview(models.AbstractModel):
    _inherit = "training.mock.exam.service"

    @api.private
    def _question_count(self, exam):
        if exam.questions_selection == "random":
            return sum(exam.page_ids.mapped("random_questions_count"))
        return len(exam.question_ids)

    @api.private
    def _review(self, result):
        """Chapters (themes) with at least one wrong answer, in exam order, with their revision resources."""
        review = {}
        for question in result["questions"]:
            row = review.setdefault(
                question["theme"], {"name": question["theme"], "errors": 0, "total": 0, "links": []}
            )
            row["total"] += 1
            if not question["right"]:
                row["errors"] += 1
                if question["url"]:
                    row["links"].append({"title": question["title"], "url": question["url"]})
        return [row for row in review.values() if row["errors"]]

    @api.private
    def _overview(
        self,
        exam,
        attempts,
        *,
        obligation,
        can_start,
        start_url,
        attempt_url,
        back_url,
        back_label,
        place,
        contact_email,
        interrupted=None,
    ):
        """Values of the shared mock exam page (mockup 9), for any authorized context adapter.

        ``attempts`` are the person's attempts in this context, already authorized by the adapter.
        """
        env = self.env
        tz = env.user.tz or "UTC"
        now = fields.Datetime.now()
        rows, results = [], []
        # Attempts interrupted by the organisation are listed but never scored nor counted as a failure.
        interrupted = interrupted or attempts.browse()
        for number, attempt in enumerate((attempts | interrupted).sorted("id"), start=1):
            stopped = attempt in interrupted
            done = attempt.state == "done" and not stopped
            result = self._result(attempt) if done else None
            if result:
                results.append((attempt, result))
            end = attempt.end_datetime or (attempt.deadline if done else None)
            minutes = (
                round((end - attempt.start_datetime).total_seconds() / 60) if end and attempt.start_datetime else None
            )
            percentage = result["percentage"] if result else None
            rows.append(
                {
                    "number": number,
                    "date": format_datetime(env, attempt.start_datetime, tz=tz, dt_format="d MMM y, HH:mm"),
                    "minutes": minutes,
                    "score": round(percentage) if percentage is not None else None,
                    "success": bool(result and result["success"]),
                    "done": done,
                    "active": not done and not stopped and attempt.deadline and attempt.deadline > now,
                    "interrupted": stopped,
                    "url": attempt_url(attempt),
                }
            )
        rows.reverse()
        scores = [r["percentage"] for _a, r in results if r["percentage"] is not None]
        best = round(max(scores)) if scores else None
        has_active = any(row["active"] for row in rows)
        if any(r["success"] for _a, r in results):
            kind, label = "done", env._("Passed")
        elif results:
            kind, label = "regularize", env._("Not passed")
        elif has_active:
            kind, label = "ongoing", env._("In progress")
        else:
            kind, label = "upcoming", env._("To do")
        latest = results[-1][1] if results else None
        return {
            "title": exam.title,
            "obligation": {
                "optional": env._("Optional"),
                "complete": env._("Required"),
                "pass": env._("To pass"),
            }.get(obligation, ""),
            "obligation_code": obligation,
            "kind": kind,
            "label": label,
            "questions": self._question_count(exam),
            "duration": round(exam.time_limit) if exam.time_limit else None,
            "threshold": round(exam.scoring_success_min),
            "best": best,
            "done_count": len(results),
            "attempts": rows,
            "review": latest["review"] if latest else [],
            "can_start": can_start,
            "has_active": has_active,
            "start_url": start_url,
            "back_url": back_url,
            "back_label": back_label,
            "place": place,
            "contact_email": contact_email or "",
        }
