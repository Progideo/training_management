from odoo import api, fields, models
from odoo.tools.misc import format_datetime


class TrainingPortalNavigation(models.AbstractModel):
    _inherit = "training.portal.navigation"

    @api.private
    def _links(self):
        links = super()._links()
        user = self.env.user
        if not user.active or user._is_public():
            return links
        enrollments = self.env["training.exam.service"]._history_enrollments()
        recipients = (
            self.env["training.feedback.recipient"]
            .sudo()
            .search(
                [
                    ("user_id", "=", user.id),
                    ("company_id", "in", user.company_ids.ids),
                    ("campaign_id.state", "!=", "draft"),
                ]
            )
        )
        links.update(
            exams=bool(
                self.env["survey.user_input"]
                .sudo()
                .search_count(
                    [
                        ("training_enrollment_id", "in", enrollments.ids),
                    ],
                    limit=1,
                )
            ),
            feedback=any(recipient._eligible() for recipient in recipients),
        )
        return links

    @api.private
    def _feedback_opens(self, campaign, enrollment):
        """A hot-satisfaction questionnaire opens at the last half-day of the training, never before the campaign."""
        if campaign.purpose != "immediate" or not enrollment:
            return campaign.opens_at
        sessions = enrollment.sudo().delivery_id.session_ids.filtered(
            lambda s: not s.cancelled and s.start_at and s.end_at
        )
        periods = [p for s in sessions for p in self.env["training.attendance.service"]._periods(s)]
        last_half_day = max((p["start"] for p in periods), default=False)
        return max(filter(None, (campaign.opens_at, last_half_day)))

    @api.private
    def _training_page_extra(self, enrollment):
        """Satisfaction questionnaires of one training, opened from its last half-day."""
        values = super()._training_page_extra(enrollment)
        user = self.env.user
        if not user.active or user._is_public():
            return values
        recipients = (
            self.env["training.feedback.recipient"]
            .sudo()
            .search(
                [
                    ("user_id", "=", user.id),
                    ("enrollment_id", "=", enrollment.id),
                    ("company_id", "in", user.company_ids.ids),
                    ("campaign_id.state", "!=", "draft"),
                    ("campaign_id.feedback_id.purpose", "in", ("immediate", "delayed")),
                ]
            )
            .filtered(lambda r: r._eligible())
        )
        service = self.env["training.feedback.service"]
        now = fields.Datetime.now()
        tz = user.tz or enrollment.sudo().delivery_id.timezone or "UTC"
        rows = []
        for campaign in recipients.campaign_id.sorted(lambda c: (c.opens_at, c.id)):
            opens = self._feedback_opens(campaign, enrollment)
            _answers, completed = service._own_answers(campaign)
            is_open = campaign.state == "open" and opens <= now <= campaign.due_at
            rows.append(
                {
                    "name": campaign.name,
                    "delayed": campaign.purpose == "delayed",
                    "url": f"/my/training-feedback/{campaign.id}",
                    "completed": completed,
                    "open": is_open,
                    "upcoming": campaign.state == "open" and now < opens,
                    "opens": format_datetime(self.env, opens, tz=tz, dt_format="d MMMM y, HH:mm"),
                    "due": format_datetime(self.env, campaign.due_at, tz=tz, dt_format="d MMMM y"),
                }
            )
        values["feedback"] = rows
        return values
