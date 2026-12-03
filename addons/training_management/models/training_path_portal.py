"""Personal path summaries, projected through the existing enrollment identity."""

from odoo import api, fields, models
from odoo.tools.misc import format_datetime, formatLang

from .training_closure import KINDS


class TrainingPathPortal(models.AbstractModel):
    _name = "training.path.portal"
    _description = "Participant Training Path Summary"

    @api.private
    def _rows(self, path_id=None):
        # The existing policy checks active identity, operating companies, exact
        # user and participant. Company affiliation alone never grants a summary.
        enrollments = (
            self.env["training.document.policy"]
            ._enrollments()
            .filtered(
                lambda e: (
                    e.state == "closed" or (e.state == "confirmed" and e.access_state not in ("suspended", "revoked"))
                )
            )
        )
        if not enrollments:
            return []
        domain = [
            ("enrollment_id", "in", enrollments.ids),
            ("withdrawn_at", "=", False),
            ("path_id.state", "=", "validated"),
        ]
        if path_id is not None:
            domain.append(("path_id", "=", path_id))
        # Narrow read-only projection after the exact personal enrollment check.
        # No privileged records, scores, reasons, files or account IDs leave it.
        references = self.env["training.path.assignment"].sudo().search(domain)
        by_path = {}
        for reference in references:
            by_path.setdefault(reference.path_id.id, {})[reference.step_id.id] = reference
        result = []
        for path in references.path_id.sorted(lambda p: (p.name, p.id)):
            own = by_path[path.id]
            steps = []
            for step in path.step_ids.sorted(lambda s: (s.sequence, s.id)):
                reference = own.get(step.id)
                enrollment = reference.enrollment_id if reference else False
                completed = reference._is_completed() if reference else False
                effective = enrollment._effective_state() if enrollment else False
                blocked = reference._is_blocked() if reference else False
                prerequisites = step.prerequisite_ids
                if path.order_policy == "mandatory":
                    prerequisites |= path.step_ids.filtered(lambda s: s.sequence < step.sequence)
                if completed:
                    status = self.env._("Completed")
                elif enrollment and enrollment.state == "closed":
                    status = self.env._("Closed")
                elif not reference:
                    status = self.env._("Not available")
                elif blocked:
                    status = self.env._("Prerequisites pending")
                else:
                    status = {
                        "active": self.env._("Available"),
                        "scheduled": self.env._("Access starts later"),
                        "expired": self.env._("Access ended"),
                    }.get(effective, self.env._("Access pending"))
                steps.append(
                    {
                        "name": step.program_id.title,
                        "hours": formatLang(self.env, step.program_id.duration_hours, digits=1),
                        "status": status,
                        "completed": completed,
                        "equivalent": bool(reference and enrollment.program_id != step.program_id),
                        "prerequisites": prerequisites.sorted(lambda s: (s.sequence, s.id)).program_id.mapped("title"),
                        "url": f"/my/trainings/{enrollment.id}" if effective == "active" else False,
                        "enrollment_id": enrollment.id if enrollment else False,
                        "blocked": bool(reference and not completed and blocked),
                        "step_id": step.id,
                        "prerequisite_step_ids": prerequisites.ids,
                        "course": step.course_id.name or step.program_id.title,
                    }
                )
            result.append(
                {
                    "id": path.id,
                    "name": path.name,
                    "hours": formatLang(self.env, path.duration_hours, digits=1),
                    "mandatory": path.order_policy == "mandatory",
                    "steps": steps,
                    "completed": sum(s["completed"] for s in steps),
                    "total": len(steps),
                }
            )
        return result

    @api.private
    def _page(self, path_id):
        """Values of the trainer-led path page, on the model of the online path page; None if not the user's."""
        rows = self._rows(path_id)
        if not rows:
            return None
        env = self.env
        tz = env.user.tz or "UTC"
        now = fields.Datetime.now()
        path = rows[0]
        policy = env["training.document.policy"]
        numbers = {step["step_id"]: n for n, step in enumerate(path["steps"], start=1)}
        modules = []
        for number, step in enumerate(path["steps"], start=1):
            enrollment = (
                env["training.enrollment"].sudo().browse(step["enrollment_id"]) if step["enrollment_id"] else None
            )
            sessions = (
                enrollment.delivery_id.session_ids.filtered(
                    lambda s: not s.cancelled and s.start_at and s.end_at
                ).sorted("start_at")
                if enrollment
                else env["training.session"]
            )
            details = [env._("Instructor-led training")]
            days = {
                fields.Datetime.context_timestamp(env.user.with_context(tz=tz), s.start_at).date() for s in sessions
            }
            if days:
                details.append(env._("%(count)s day(s)", count=len(days)))
                dates = [
                    format_datetime(env, value, tz=tz, dt_format="d MMM y")
                    for value in (sessions[:1].start_at, sessions[-1:].end_at)
                ]
                details.append(" – ".join(dict.fromkeys(dates)))
            places = ", ".join(dict.fromkeys(s.location or s.room_id.name for s in sessions if s.location or s.room_id))
            if places:
                details.append(places)
            note = ""
            if step["completed"]:
                kind, label, button = "done", env._("Completed"), env._("View")
            elif step["url"] and sessions[:1].start_at and sessions[:1].start_at <= now:
                kind, label, button = "ongoing", env._("Ongoing"), env._("Open training")
            elif step["url"]:
                kind, label, button = "upcoming", env._("Upcoming"), env._("Open training")
            else:
                kind, label, button = "waiting", env._("Upcoming"), ""
                waiting = [numbers[step_id] for step_id in step["prerequisite_step_ids"] if step_id in numbers]
                note = (
                    env._("Opens at the end of module %(number)s", number=max(waiting))
                    if waiting and step["blocked"]
                    else step["status"]
                )
            certificates = (
                env["training.document"]
                .sudo()
                .search(
                    [("dossier_id.enrollment_id", "=", enrollment.id), ("kind", "in", list(dict(KINDS)))],
                    order="created_at desc, id desc",
                )
                if enrollment
                else env["training.document"]
            )
            certificate = next((d for d in certificates if policy._can_read(d)), None)
            modules.append(
                {
                    "number": number,
                    "title": step["course"],
                    "detail": " · ".join(details),
                    "note": note,
                    "kind": kind,
                    "label": label,
                    "button": button,
                    "url": step["url"],
                    "equivalent": step["equivalent"],
                    "enrollment_id": step["enrollment_id"],
                    "certificate": {
                        "url": f"/web/content/training.document/{certificate.id}/data/{certificate.filename}?download=true",
                        "date": format_datetime(env, certificate.created_at, tz=tz, dt_format="d MMMM y"),
                    }
                    if certificate
                    else False,
                }
            )
        current = next((m for m in modules if m["kind"] in ("ongoing", "upcoming") and m["url"]), None)
        if path["total"] and path["completed"] >= path["total"]:
            kind, label = "done", env._("Completed")
        elif any(m["kind"] in ("ongoing", "done") for m in modules):
            kind, label = "ongoing", env._("Ongoing")
        else:
            kind, label = "upcoming", env._("Upcoming")
        company = env["training.path"].sudo().browse(path["id"]).company_id
        return dict(
            path,
            kind=kind,
            label=label,
            modules=modules,
            current=current,
            percentage=round(100 * path["completed"] / path["total"]) if path["total"] else 0,
            ongoing=len([m for m in modules if m["kind"] == "ongoing"]),
            contact_email=company.email or "",
        )

    @api.private
    def _context(self, enrollment):
        """The path a training belongs to for this person, for the « Your path » band; False if none."""
        reference = (
            self.env["training.path.assignment"]
            .sudo()
            .search(
                [
                    ("enrollment_id", "=", enrollment.id),
                    ("withdrawn_at", "=", False),
                    ("path_id.state", "=", "validated"),
                ],
                limit=1,
            )
        )
        page = self._page(reference.path_id.id) if reference else None
        if not page:
            return False
        modules = [dict(m, current=m["enrollment_id"] == enrollment.id) for m in page["modules"]]
        return {
            "name": page["name"],
            "url": "/my/training-paths/%s" % page["id"],
            "index": next((m["number"] for m in modules if m["current"]), 0),
            "count": len(modules),
            "modules": modules,
        }
