"""Read-only path navigation in the native authenticated participant portal."""

from odoo import http
from odoo.http import request

from .material_portal import TrainingParticipantPortal


class TrainingPathPortal(http.Controller):
    @http.route(
        ["/my/training-paths", "/my/training-paths/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
        methods=["GET"],
    )
    def paths(self, page=1, **kwargs):
        # « My courses » lists every path in its « My learning paths » block.
        return request.redirect("/my/trainings#courses_paths", code=303)

    @http.route("/my/training-paths/<int:path_id>", type="http", auth="user", website=True, methods=["GET"])
    def path(self, path_id, **kwargs):
        page = request.env["training.path.portal"]._page(path_id)
        if not page:
            raise request.not_found()
        return TrainingParticipantPortal._private(
            request.render("training_management.portal_training_path", {"path": page})
        )
