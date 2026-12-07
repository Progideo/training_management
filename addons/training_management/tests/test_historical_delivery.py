"""A delivery taken over from another system: participants enrolled after its sessions."""

from datetime import datetime
from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .test_attendance import AttendanceCase


@tagged("post_install", "-at_install")
class TestHistoricalDelivery(AttendanceCase, HttpCase):
    def past_delivery(self, **values):
        delivery = self.delivery(
            kind="session",
            start_at="2027-01-01",
            end_at="2027-02-01",
            timezone="UTC",
            access_policy="months",
            access_months=12,
            access_days=0,
            **values,
        )
        session = self.scheduled_session(delivery)
        delivery.action_confirm(conflict_reason="Fictional overlapping fixture")
        return delivery, session

    def test_external_reference_is_unique_in_the_company(self):
        delivery, _session = self.past_delivery(external_reference="O19-EV-42")
        self.assertEqual(delivery.external_reference, "O19-EV-42")
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.past_delivery(external_reference="O19-EV-42")
        self.assertTrue(self.past_delivery(external_reference="O19-EV-43")[0])

    def test_enrolled_after_the_sessions_signs_nothing_and_keeps_access(self):
        delivery, session = self.past_delivery()
        later = datetime(2027, 3, 1, 10)
        with patch("odoo.fields.Datetime.now", return_value=later):
            enrollment = self.opened(delivery)
            delivery.with_user(self.coordinator).action_start()
            delivery.with_user(self.coordinator).action_deliver()
            self.assertEqual(delivery.state, "delivered")
            self.assertEqual(enrollment.sudo().access_state, "active")
            self.assertEqual(enrollment.sudo().access_end, datetime(2028, 3, 1, 10))
            # Not counted as incomplete attendance in the training dashboard.
            row = self.env["training.dashboard.service"].with_user(self.coordinator)._participant(enrollment.id)
            self.assertFalse(row["attendance_incomplete"])
            # No half-day before the enrollment is offered or accepted for signature.
            key = self.service()._periods(session)[0]["key"]
            with self.assertRaises(ValidationError):
                self.service()._declare(
                    enrollment.id,
                    session.id,
                    0,
                    0,
                    accepted=True,
                    period_key=key,
                    definition=self.service()._definition(session),
                )
        self.authenticate(self.portal.login, self.portal.login)
        with patch("odoo.fields.Datetime.now", return_value=later):
            page = self.url_open(f"/my/trainings/{enrollment.id}/attendance")
            self.assertEqual(page.status_code, 200)
            self.assertNotIn(f'value="{key}"', page.text)
            self.assertNotIn(f"attendance-{enrollment.id}-{session.id}-{key}", page.text)
            self.assertEqual(self.url_open(f"/my/trainings/{enrollment.id}").status_code, 200)
