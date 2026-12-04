"""No portal ORM rights, arbitrary assignees, attachment URLs or internal notes."""

from uuid import uuid4

from odoo import http
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.http import request
from odoo.addons.portal.controllers.portal import pager as portal_pager

from odoo.tools.misc import format_date, format_datetime

from .courses_page import TrainingCoursesMixin
from .material_portal import TrainingParticipantPortal


class QualityPortal(http.Controller):
    @http.route(
        ["/my/training-complaints", "/my/training-complaints/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
        methods=["GET"],
    )
    def complaints(self, page=1, **kwargs):
        return self._complaints_page(page=page)

    @http.route("/my/training-complaints/new", type="http", auth="user", website=True, methods=["GET", "POST"])
    def new_complaint(self, **post):
        service = request.env["training.quality.service"]
        error = False
        if request.httprequest.method == "POST":
            try:
                with request.env.cr.savepoint():
                    row = service._receive(
                        int(post.get("enrollment_id", 0)),
                        post.get("submission_key"),
                        post.get("subject"),
                        post.get("description"),
                    )
                return request.redirect("/my/training-complaints/%s" % row.id, code=303)
            except (AccessError, MissingError):
                raise request.not_found()
            except (ValueError, ValidationError) as exc:
                error = (
                    str(exc) if isinstance(exc, ValidationError) else request.env._("Check your enrollment selection.")
                )
        # A training page link preselects its enrollment.
        return self._complaints_page(
            error=error,
            key=post.get("submission_key"),
            form_values=post if error or request.httprequest.method == "GET" else {},
        )

    def _complaints_page(self, page=1, error=False, key=None, form_values=None):
        """My complaints and the form of a new one, on one page."""
        service = request.env["training.quality.service"]
        domain = service._visible_domain()
        model = request.env["training.complaint"].sudo()
        pager = portal_pager(url="/my/training-complaints", total=model.search_count(domain), page=page, step=40)
        rows = []
        for record in model.search(domain, offset=pager["offset"], limit=40, order="received_at desc, id desc"):
            values = service._values(record)
            values["training"] = TrainingCoursesMixin._delivery_title(record.enrollment_id.delivery_id)
            values["received"] = format_date(request.env, values["received_at"], date_format="d MMM y")
            rows.append(values)
        enrollments = request.env["training.enrollment"].sudo().search(service._enrollment_domain())
        return TrainingParticipantPortal._private(
            request.render(
                "training_management.portal_complaints",
                {
                    "rows": rows,
                    "pager": pager,
                    "enrollments": [
                        {"id": e.id, "name": TrainingCoursesMixin._delivery_title(e.delivery_id)} for e in enrollments
                    ],
                    "error": error,
                    "key": key or str(uuid4()),
                    "form_values": form_values or {},
                },
            )
        )

    @http.route("/my/training-complaints/<int:complaint_id>", type="http", auth="user", website=True, methods=["GET"])
    def complaint(self, complaint_id, **kwargs):
        try:
            service = request.env["training.quality.service"]
            record = service._complaint(complaint_id)
            values = service._values(record)
            values["training"] = TrainingCoursesMixin._delivery_title(record.sudo().enrollment_id.delivery_id)
            values["received"] = format_datetime(request.env, values["received_at"], dt_format="d MMM y, HH:mm")
            resolved = record.sudo().resolved_at
            values["resolved"] = format_date(request.env, resolved, date_format="d MMM y") if resolved else False
            return TrainingParticipantPortal._private(request.render("training_management.portal_complaint", values))
        except (AccessError, MissingError):
            raise request.not_found()
