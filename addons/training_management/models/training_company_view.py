"""What a client representative sees: trainings, employees' attendance and documents, never results."""

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import format_datetime

from .training_closure import KINDS


class TrainingCompanyView(models.AbstractModel):
    _inherit = "training.company.service"

    @api.private
    def _company_allocations(self):
        """Allocations the user may open; each one passes the exact grant check."""
        allocations = self.env["training.seat.allocation"].sudo()
        for allocation in self._grants().allocation_ids:
            try:
                allocations |= self._allocation(allocation.id)
            except AccessError:
                continue
        return allocations

    @api.private
    def _employees(self, allocation):
        return allocation.enrollment_ids.filtered(lambda e: e.state in ("confirmed", "closed")).sudo()

    @api.private
    def _sessions_of(self, delivery):
        return (
            delivery.sudo()
            .session_ids.filtered(lambda s: not s.cancelled and s.start_at and s.end_at)
            .sorted("start_at")
        )

    @api.private
    def _company_attendance(self, enrollments, year=None):
        """Validated present half-days / elapsed applicable half-days, per enrollment id."""
        now = fields.Datetime.now()
        service = self.env["training.attendance.service"]
        dashboard = self.env["training.dashboard.service"].sudo()
        records = {
            (r.session_id.id, r.period_key, r.enrollment_id.id): r
            for r in self.env["training.attendance"].sudo().search([("enrollment_id", "in", enrollments.ids)])
        }
        result = {}
        for enrollment in enrollments:
            present = due = 0
            for session in self._sessions_of(enrollment.delivery_id):
                if session.start_at > now or not dashboard._eligible_at(enrollment, min(now, session.start_at)):
                    continue
                for period in service._periods(session):
                    if period["start"] > now or (year and period["start"].year != year):
                        continue
                    due += 1
                    record = records.get((session.id, period["key"], enrollment.id)) or records.get(
                        (session.id, "legacy", enrollment.id)
                    )
                    present += bool(record and record.state == "validated" and not record.absent)
            result[enrollment.id] = (present, due)
        return result

    @api.private
    def _rate(self, pairs):
        present, due = sum(p for p, _d in pairs), sum(d for _p, d in pairs)
        return round(100 * present / due) if due else None

    @api.private
    def _status(self, delivery, sessions):
        now = fields.Datetime.now()
        if delivery.state == "cancelled":
            return "regularize", self.env._("Cancelled")
        if not sessions or sessions[0].start_at > now:
            return "upcoming", self.env._("Upcoming")
        if sessions[-1].end_at < now or delivery.state in ("delivered", "closed"):
            return "done", self.env._("Finished")
        return "ongoing", self.env._("Ongoing")

    @api.private
    def _dates(self, sessions):
        tz = self.env.user.tz or "UTC"
        dates = [
            format_datetime(self.env, value, tz=tz, dt_format="d MMMM y")
            for value in (sessions[:1].start_at, sessions[-1:].end_at)
            if value
        ]
        return " – ".join(dict.fromkeys(dates))

    @api.private
    def _certificates(self, enrollments):
        """Certificates shared with this representative, per enrollment id."""
        policy = self.env["training.document.policy"]
        docs = (
            self.env["training.document"]
            .sudo()
            .search(
                [
                    ("dossier_id.enrollment_id", "in", enrollments.ids),
                    ("kind", "in", list(dict(KINDS))),
                    ("client_shared", "=", True),
                    ("recipient_ids", "in", self.env.user.partner_id.ids),
                ],
                order="created_at desc",
            )
        )
        result = {}
        for doc in docs:
            if doc.dossier_id.enrollment_id.id not in result and policy._can_read(doc):
                result[doc.dossier_id.enrollment_id.id] = {
                    "url": "/web/content/training.document/%s/data/%s?download=true" % (doc.id, doc.filename),
                    "date": format_datetime(
                        self.env, doc.created_at, tz=self.env.user.tz or "UTC", dt_format="d MMMM y"
                    ),
                }
        return result

    @api.private
    def _company_progress(self, enrollment):
        """Required learning activities completed, as a percentage; never a score."""
        service = self.env["training.learning.service"].sudo()
        required = enrollment.delivery_id.sudo().learning_activity_ids.filtered(lambda a: not a.optional)
        if not required:
            return None
        return round(100 * sum(bool(service._complete(enrollment, a)) for a in required) / len(required))

    @api.private
    def _training_row(self, allocation):
        delivery = allocation.delivery_id.sudo()
        sessions = self._sessions_of(delivery)
        kind, label = self._status(delivery, sessions)
        employees = self._employees(allocation)
        attendance = self._company_attendance(employees)
        rate = self._rate(attendance.values())
        details = [self._dates(sessions)]
        if kind == "upcoming" and allocation.quantity:
            details.append(
                self.env._(
                    "%(assigned)s of %(total)s seats assigned",
                    assigned=allocation.quantity - allocation.unnamed_seats,
                    total=allocation.quantity,
                )
            )
        else:
            details.append(self.env._("%(count)s employee(s)", count=len(employees)))
        if rate is not None:
            details.append(self.env._("attendance %(rate)s %%", rate=rate))
        url = "/my/company-trainings/%s" % allocation.id
        program = delivery.program_id
        can_nominate = allocation._available() and delivery.state not in ("closed", "cancelled", "delivered")
        if kind == "upcoming" and can_nominate:
            button, url = self.env._("Enrol"), url + "#company-nominate"
        elif kind == "done":
            button, url = self.env._("Documents"), url + "#company-documents"
        else:
            button = self.env._("Follow")
        return {
            "label": label,
            "kind": kind,
            "name": program.course_id.name or program.title or delivery.name,
            "detail": " · ".join(d for d in details if d),
            "url": url,
            "button": button,
            "primary": kind == "ongoing",
            "progress": False,
            "sort": (
                ("ongoing", "upcoming", "done", "regularize").index(kind),
                sessions[:1].start_at or delivery.create_date,
            ),
            "employees": employees,
        }

    @api.private
    def _overview(self):
        """Values of the representative's page: trainings, documents and yearly attendance."""
        allocations = self._company_allocations()
        rows = sorted((self._training_row(a) for a in allocations), key=lambda row: row["sort"])
        # Finished trainings last, the most recent first.
        done = sorted((r for r in rows if r["kind"] in ("done", "regularize")), key=lambda r: r["sort"], reverse=True)
        rows = [r for r in rows if r["kind"] not in ("done", "regularize")] + done
        year = fields.Date.context_today(self).year
        employees = allocations.enrollment_ids.filtered(lambda e: e.state in ("confirmed", "closed")).sudo()
        yearly = self._company_attendance(employees, year=year)
        documents = []
        for allocation in allocations:
            name = allocation.delivery_id.sudo().program_id.course_id.name or allocation.delivery_id.sudo().name
            for doc in (
                self.env["training.company.document"]
                .sudo()
                .search([("allocation_id", "=", allocation.id), ("released", "=", True)])
            ):
                documents.append(
                    {
                        "name": doc.name,
                        "detail": name,
                        "url": "/my/company-trainings/%s/documents/%s" % (allocation.id, doc.id),
                        "button": self.env._("Download"),
                    }
                )
            certificates = self._certificates(self._employees(allocation))
            if certificates:
                documents.append(
                    {
                        "name": self.env._(
                            "Certificates — %(training)s (%(count)s)", training=name, count=len(certificates)
                        ),
                        "detail": "",
                        "url": "/my/company-trainings/%s#company-documents" % allocation.id,
                        "button": self.env._("View"),
                    }
                )
        trained = employees.filtered(lambda e: any(s.start_at.year == year for s in self._sessions_of(e.delivery_id)))
        return {
            "customers": ", ".join(dict.fromkeys(allocations.customer_id.commercial_partner_id.mapped("name"))),
            "trainings": [{k: v for k, v in row.items() if k != "employees"} for row in rows],
            "documents": documents,
            "year": year,
            "year_rate": self._rate(yearly.values()),
            "trained": len(trained.participant_id),
            "training_count": len(allocations),
            "contact_email": allocations.company_id[:1].email or "",
        }

    @api.private
    def _company_training(self, allocation):
        """Banner, employees (attendance and certificate, never results), schedule and documents."""
        delivery = allocation.delivery_id.sudo()
        sessions = self._sessions_of(delivery)
        kind, label = self._status(delivery, sessions)
        employees = self._employees(allocation)
        attendance = self._company_attendance(employees)
        certificates = self._certificates(employees)
        states = dict(self.env["training.enrollment"]._fields["state"]._description_selection(self.env))
        program = delivery.program_id
        tz = self.env.user.tz or "UTC"
        return {
            "title": program.course_id.name or program.title or delivery.name,
            "status": label,
            "status_kind": kind,
            "customer": allocation.customer_id.commercial_partner_id.name,
            "dates": self._dates(sessions),
            "places": ", ".join(
                dict.fromkeys(s.location or s.room_id.name for s in sessions if s.location or s.room_id)
            ),
            "rate": self._rate(attendance.values()),
            # Every enrollment of the allocation is listed; attendance only counts confirmed ones.
            "employees": [
                {
                    "name": e.participant_id.name,
                    "state": "" if e in employees else states.get(e.state, ""),
                    "present": attendance.get(e.id, (0, 0))[0],
                    "due": attendance.get(e.id, (0, 0))[1],
                    "low": e.id in attendance and attendance[e.id][1] and attendance[e.id][0] < attendance[e.id][1],
                    "progress": self._company_progress(e) if e in employees else None,
                    "certificate": certificates.get(e.id),
                    "closed": e.state == "closed",
                }
                for e in allocation.enrollment_ids.sudo().sorted(lambda e: e.participant_id.name or "")
            ],
            "agenda": [
                {
                    "name": s.name,
                    "day": format_datetime(self.env, s.start_at, tz=tz, dt_format="EEE d MMM y"),
                    "hours": "%s–%s"
                    % (
                        format_datetime(self.env, s.start_at, tz=tz, dt_format="HH:mm"),
                        format_datetime(self.env, s.end_at, tz=tz, dt_format="HH:mm"),
                    ),
                    "location": s.location or s.room_id.name or "",
                }
                for s in sessions
            ],
            "trainer_names": ", ".join(sessions.instructor_id.mapped("name")),
            "contact_email": delivery.company_id.email or "",
        }
