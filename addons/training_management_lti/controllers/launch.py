"""Participant and tutor use distinct POST routes. The role and target never come from the browser."""

from urllib.parse import parse_qsl

from odoo import http
from odoo.http import request
from odoo.addons.training_lti.controllers.launch import exchange, require


class Workshop(http.Controller):
    @http.route(
        "/my/trainings/<int:enrollment_id>/lti/<int:activity_id>/start",
        type="http",
        auth="user",
        methods=["POST"],
        csrf=True,
        sitemap=False,
    )
    def start(self, enrollment_id, activity_id, **kw):
        return self._start(enrollment_id, activity_id, kw, tutor=False)

    @http.route(
        "/my/training-tutoring/<int:enrollment_id>/lti/<int:activity_id>/demo",
        type="http",
        auth="user",
        methods=["POST"],
        csrf=True,
        sitemap=False,
    )
    def demo(self, enrollment_id, activity_id, **kw):
        return self._start(enrollment_id, activity_id, kw, tutor=True)

    def _start(self, enrollment_id, activity_id, kw, *, tutor):
        def initiate(service, session, origin):
            require(not kw and not request.httprequest.query_string)
            enrollment = request.env["training.learning.service"]._enrollment(enrollment_id, tutor=tutor)
            binding = (
                request.env["training.lti.binding"]
                .sudo()
                .search(
                    [
                        ("activity_id", "=", activity_id),
                        ("company_id", "=", enrollment.company_id.id),
                        ("activity_id.delivery_id", "=", enrollment.delivery_id.id),
                    ],
                    limit=1,
                )
            )
            require(binding)
            url = service._begin("tm_tutor" if tutor else "tm", enrollment.id, binding.id, session, origin)
            action, query = url.split("?", 1)
            return action, parse_qsl(query, strict_parsing=True)

        return exchange("init", initiate)
