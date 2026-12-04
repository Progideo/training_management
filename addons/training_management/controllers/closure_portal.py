from odoo import http
from odoo.http import request
from odoo.tools.misc import format_date

from .courses_page import TrainingCoursesMixin


# Most expected document first.
ORDER = ("completion", "achievement", "participation")


class TrainingDocumentsPortal(http.Controller):
    @http.route("/my/training-documents", type="http", auth="user", website=True, methods=["GET"])
    def documents(self, **kwargs):
        user = request.env.user
        # Search only candidate authorization metadata. Each candidate is then
        # checked against the real user's company, identity and explicit grant.
        docs = (
            request.env["training.document"]
            .sudo()
            .search(
                [
                    ("company_id", "in", user.company_ids.ids),
                    "|",
                    ("dossier_id.enrollment_id.user_id", "=", user.id),
                    ("dossier_id.client_contact_ids", "in", user.partner_id.ids),
                ],
                order="created_at desc, id desc",
            )
        )
        policy = request.env["training.document.policy"]
        docs = docs.filtered(policy._can_read)
        labels = {
            "participation": request.env._("Attendance certificate"),
            "completion": request.env._("Certificate of completion"),
            "achievement": request.env._("Learning outcomes certificate"),
            "client": request.env._("Document for your company"),
            "internal": request.env._("Internal document"),
        }

        def row(document):
            return {
                "name": labels.get(document.kind, document.filename),
                "filename": document.filename,
                "date": format_date(request.env, document.created_at.date(), date_format="d MMM y"),
                "size": self._size(len(document.data.content) if document.data else 0),
                "url": f"/web/content/training.document/{document.id}/data/{document.filename}?download=true",
            }

        trainings = []
        own = docs.filtered(lambda d: d.dossier_id.enrollment_id.user_id == user)
        enrollments = policy._enrollments()
        # The person's own trainings: issued documents first, then those still to come.
        for enrollment in own.dossier_id.enrollment_id | enrollments:
            mine = own.filtered(lambda d, e=enrollment: d.dossier_id.enrollment_id == e).sorted(
                lambda d: ORDER.index(d.kind) if d.kind in ORDER else 9
            )
            if not mine and enrollment._effective_state() != "active":
                continue
            trainings.append(self._training(enrollment, [row(d) for d in mine]))
        shared = docs - own
        companies = [
            dict(
                self._training(enrollment, [row(d) for d in shared if d.dossier_id.enrollment_id == enrollment]),
                url=False,
            )
            for enrollment in shared.dossier_id.enrollment_id
        ]
        response = request.render(
            "training_management.portal_documents", {"trainings": trainings, "companies": companies}
        )
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    @staticmethod
    def _training(enrollment, rows):
        delivery = enrollment.sudo().delivery_id
        return {
            "title": TrainingCoursesMixin._delivery_title(delivery),
            "detail": delivery.name,
            "url": "/my/trainings/%s" % enrollment.id,
            "documents": rows,
            "participant": enrollment.sudo().participant_id.name,
        }

    @staticmethod
    def _size(size):
        if size >= 1024 * 1024:
            return request.env._("%(size).1f MB", size=size / 1024 / 1024)
        return request.env._("%(size)s KB", size=max(1, round(size / 1024)))
