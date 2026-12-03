"""Authenticated, non-cacheable dashboard with fresh server-side scope checks."""

from odoo import http
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.http import request
from odoo.addons.portal.controllers.portal import pager as portal_pager

from .material_portal import TrainingParticipantPortal
from .portal_utils import portal_datetime

# Participants listed per page on the follow-up screen.
PAGE_STEP = 20


class DashboardPortal(http.Controller):
    @http.route("/my/training-dashboard", type="http", auth="user", website=True, methods=["GET"])
    def deliveries(self, **kwargs):
        return TrainingParticipantPortal._private(
            request.render(
                "training_management.portal_dashboard_deliveries",
                {"deliveries": request.env["training.dashboard.service"]._deliveries()},
            )
        )

    @http.route(
        ["/my/training-dashboard/<int:delivery_id>", "/my/training-dashboard/<int:delivery_id>/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
        methods=["GET"],
    )
    def dashboard(self, delivery_id, page=1, **kwargs):
        service = request.env["training.dashboard.service"]
        try:
            # Authorize before parsing filters, including on the error path.
            delivery = service._delivery(delivery_id)
            issue = kwargs.get("issue", "all")
            name = (kwargs.get("name") or "").strip()
            try:
                values = service._dashboard(delivery_id, page=page, issue=issue, name=name, step=PAGE_STEP)
            except ValidationError as error:
                # An invalid follow-up filter from a hand-edited link: no fabricated totals.
                values = {
                    "name": delivery.name,
                    "program": delivery.program_id.display_name,
                    "company": delivery.company_id.name,
                    "filter_error": str(error),
                }
            else:
                pager = portal_pager(
                    url="/my/training-dashboard/%s" % delivery_id,
                    total=values["population"],
                    page=page,
                    step=PAGE_STEP,
                    url_args={k: v for k, v in (("issue", issue), ("name", name)) if v and v != "all"},
                )
                values.update(pager=pager, filter_error=False)
            values.update(
                issue=issue,
                search=name,
                issues=dict(
                    [
                        ("attendance", request.env._("Attendance to review")),
                        ("feedback", request.env._("Feedback expected")),
                        ("evaluation", request.env._("Evaluation to finish / validate")),
                        ("overdue", request.env._("Overdue")),
                    ]
                ),
            )
            if not values["filter_error"]:
                values["extracted_at"] = portal_datetime(values["extracted_at"])
                for row in values["rows"]:
                    for attendance in row["attendance"]:
                        attendance["date"] = portal_datetime(attendance["date"])
                        for event in attendance["history"]:
                            event["date"] = portal_datetime(event["date"])
                    for item in row["feedback"] + row["evaluations"]:
                        item["due"] = portal_datetime(item["due"])
                for notice in values["notifications"]:
                    notice["date"] = portal_datetime(notice["date"])
            # Counts and attention points cover the whole confirmed population, whatever the filters.
            population = service._dashboard(delivery.id, state="confirmed")["rows"]
            view = service._trainer_view(delivery, population)
            view["supervisor"] = service._supervises(delivery)
            view["attention"] = service._attention(delivery, population, view) if view["supervisor"] else []
            view["reminded"] = kwargs.get("reminded") == "1"
            # Materials are shown to the people who run a session, as on the former session page.
            view["materials"] = TrainingParticipantPortal._material_rows(delivery) if view["trainer"] else []
            values.update(view=view, delivery_id=delivery.id)
            return TrainingParticipantPortal._private(
                request.render(
                    "training_management.portal_dashboard", values, status=400 if values["filter_error"] else 200
                )
            )
        except (AccessError, MissingError, ValidationError):
            raise request.not_found() from None

    @http.route(
        "/my/training-dashboard/<int:delivery_id>/remind",
        type="http",
        auth="user",
        website=True,
        methods=["POST"],
    )
    def remind(self, delivery_id, key="", **kwargs):
        service = request.env["training.dashboard.service"]
        try:
            delivery = service._delivery(delivery_id)
            service._remind(delivery, key)
        except (AccessError, MissingError, ValidationError):
            raise request.not_found() from None
        return TrainingParticipantPortal._private(
            request.redirect(f"/my/training-dashboard/{delivery_id}?reminded=1#training-attention")
        )
