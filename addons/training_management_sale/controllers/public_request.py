import uuid

from odoo import http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

from odoo.addons.training_management.controllers.public_catalogue import TrainingPublicCatalogue
from odoo.addons.training_management.controllers.material_portal import TrainingParticipantPortal


class TrainingPublicRequest(http.Controller):
    @http.route("/formations/demande", type="http", auth="public", website=True, methods=["GET", "POST"])
    def training_request(self, **post):
        programs = TrainingPublicCatalogue._programs()
        company = TrainingPublicCatalogue._company()
        error = False
        keys = (
            "contact",
            "email",
            "organisation",
            "phone",
            "kind",
            "request_type",
            "program",
            "course",
            "objectives",
            "level",
            "count",
            "country",
            "mode",
            "currency",
            "date_from",
            "date_to",
            "tools",
            "advice",
            "dates_flexible",
        )
        values = {k: post.get(k, "") for k in keys}
        course_id = values.pop("course")
        course = request.env["training.course"]
        if course_id:
            if not course_id.isascii() or not course_id.isdecimal() or len(course_id) > 10:
                raise request.not_found()
            course = course._published_catalogue_course(company, int(course_id))
            if not course:
                raise request.not_found()
            values["course"] = course_id
            programs = programs.filtered(lambda program: program.course_id.id == course.id)
        if request.httprequest.method == "POST":
            token = post.get("submission_token", "")
            tokens = request.session.get("training_request_tokens", [])
        if request.httprequest.method == "POST" and token not in tokens:
            # #71: an expired or replayed form is shown again with a message, not a page not found.
            error = request.env._("This form has expired. Check your request, then send it again.")
            token = uuid.uuid4().hex
            request.session["training_request_tokens"] = (tokens + [token])[-20:]
        elif request.httprequest.method == "POST":
            try:
                self._check_request_captcha()
                with request.env.cr.savepoint():
                    request.env["crm.lead"]._submit_public_request(
                        company,
                        values,
                        token,
                        request.httprequest.files.get("specification"),
                    )
                return TrainingParticipantPortal._private(
                    request.render("training_management_sale.request_received", {})
                )
            except (UserError, ValidationError) as exc:
                error = str(exc)
        else:
            token = uuid.uuid4().hex
            request.session["training_request_tokens"] = (request.session.get("training_request_tokens", []) + [token])[
                -20:
            ]
            values["kind"] = values["kind"] if values["kind"] in ("group", "individual") else "group"
            values["request_type"] = values["request_type"] or (
                "catalogue" if values["program"] or course else "custom"
            )
            values["count"] = values["count"] or "1"
            selected = programs.filtered(lambda program: str(program.id) == values["program"])
            if selected and not values["mode"]:
                values["mode"] = selected.delivery_mode
        return TrainingParticipantPortal._private(
            request.render(
                "training_management_sale.public_request",
                {
                    "values": values,
                    "course": {"id": course.id, "name": course.name} if course else False,
                    "error": error,
                    "token": token,
                    "programs": [{"id": p.id, "title": p.title, "version": p.version} for p in programs],
                    "currencies": request.env["res.currency"].sudo().search([]),
                    "countries": [(c.id, c.name) for c in request.env["res.country"].sudo().search([])],
                },
            )
        )

    @staticmethod
    def _check_request_captcha():
        """Apply the website's anti-robot check (Turnstile or reCAPTCHA) when one is installed.

        The native check is inactive until its keys are set, and it raises a user
        error when the visitor's token is missing or rejected.
        """
        ir_http = request.env["ir.http"]
        if hasattr(ir_http, "_verify_request_recaptcha_token"):
            ir_http._verify_request_recaptcha_token("training_request")


class TrainingCommercialCatalogue(TrainingPublicCatalogue):
    def _catalogue_options(self, kind="", **kwargs):
        options = super()._catalogue_options(**kwargs)
        options["kind"] = kind if kind in ("group", "individual") else ""
        return options

    @http.route()
    def course(self, course_id, **kwargs):
        response = super().course(course_id, **kwargs)
        if getattr(response, "is_qweb", False):
            response.qcontext["kind"] = kwargs.get("kind") if kwargs.get("kind") in ("group", "individual") else ""
        return response
