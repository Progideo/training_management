"""The enrollment and frozen activity are checked again on OIDC authorization."""

import logging
from uuid import uuid4

from odoo import http
from odoo.exceptions import AccessError, ConcurrencyError, LockError, MissingError, ValidationError
from odoo.http import request


from . import origin
from ..protocol import Refused, require
from ..transfer import form_page

_logger = logging.getLogger(__name__)
DENIED = (AccessError, LockError, MissingError, ValidationError, Refused)


def retry_lock(error, tries=3):
    """Let Odoo restart the request on a passing lock; the caller refuses it after the last try."""
    environ = request.httprequest.environ
    environ["training.lock_tries"] = environ.get("training.lock_tries", 0) + 1
    if environ["training.lock_tries"] < tries:
        raise ConcurrencyError("Access is being updated; retry with a fresh snapshot") from error


def private(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def trace(step, outcome, reference):
    # Limit persistence to an authenticated account on a known company origin.
    user = request.env.user
    if not request.session.uid or user._is_public():
        return
    issuer = (
        request.env["training.lti.issuer"]
        .sudo()
        .search(
            [
                ("origin", "=", origin.canonical()),
                ("company_id", "in", user.company_ids.ids),
            ],
            limit=1,
        )
    )
    if issuer:
        request.env["training.lti.event"].sudo().create(
            {
                "company_id": issuer.company_id.id,
                "reference": reference,
                "step": step,
                "outcome": outcome,
            }
        )


def exchange(step, operation):
    reference = uuid4().hex[:16]
    try:
        with request.env.cr.savepoint():
            require(request.session.uid and request.session.uid == request.env.uid)
            require(not request.env.user._is_public())
            action, pairs = operation(request.env["training.lti.launch"], request.session.sid, origin.canonical())
            html, policy = form_page(action, pairs, initiation=step == "init")
            response = private(
                request.make_response(
                    html,
                    headers=[
                        ("Content-Type", "text/html; charset=utf-8"),
                        ("Content-Security-Policy", policy),
                        ("X-Frame-Options", "DENY"),
                        ("Cross-Origin-Opener-Policy", "same-origin"),
                    ],
                )
            )
    except DENIED as exc:
        if isinstance(exc, LockError):
            retry_lock(exc)
        code = (
            "busy"
            if isinstance(exc, LockError)
            else "config"
            if isinstance(exc, ValidationError)
            else "invalid"
            if isinstance(exc, Refused)
            else "disabled"
        )
        trace(step, code, reference)
        _logger.info("LTI %s refused %s %s", step, type(exc).__name__, reference)
        return private(
            request.make_response(
                "Ouverture impossible. Revenez à votre formation et relancez l’activité. "
                "Si le problème persiste, communiquez cette référence au support : " + reference,
                headers=[("Content-Type", "text/plain; charset=utf-8")],
                status=403,
            )
        )
    trace(step, "issued", reference)
    _logger.info("LTI %s form_issued %s", step, reference)
    return response


class Launch(http.Controller):
    @http.route(
        "/training/lti/authorize", type="http", auth="public", methods=["GET"], sitemap=False, save_session=False
    )
    def authorize(self, **kw):
        def finish(service, session, origin):
            raw = request.httprequest
            require(len(raw.query_string) <= 16384 and not raw.content_length)
            form = service._finish(list(raw.args.items(multi=True)), session, origin)
            return form["launch_url"], [("state", form["state"]), ("id_token", form["id_token"])]

        return exchange("authorize", finish)
