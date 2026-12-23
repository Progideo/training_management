"""C06: configured identities and alerts never widen the recipient's grants."""

from datetime import timedelta
from email.utils import parseaddr
from unittest.mock import MagicMock, patch

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .test_attendance import AttendanceCase
from .test_quality import QualityCase
from .test_testimonial import PublicationCase


@tagged("post_install", "-at_install")
class TestNotificationAlerts(AttendanceCase):
    def setUp(self):
        super().setUp()
        self.company.write(
            {
                "training_notification_template_id": self.env["mail.template"]
                .create(
                    {
                        "name": "Fictional notification identity",
                        "model_id": self.env["ir.model"]._get_id("res.company"),
                        "email_from": "{{ object.name }} <contact@example.invalid>",
                        "reply_to": "contact@example.invalid",
                    }
                )
                .id,
                "training_notification_manager_id": self.coordinator.id,
            }
        )
        self.coordinator.partner_id.email = "manager@example.invalid"
        self.portal.partner_id.email = "participant@example.invalid"
        self.portal_b.partner_id.email = "trainer@example.invalid"

    def assert_identity(self, mails):
        self.assertTrue(mails)
        for mail in mails:
            self.assertEqual(parseaddr(mail.email_from), (self.company.name, "contact@example.invalid"))
            self.assertEqual(mail.reply_to, "contact@example.invalid")
            self.assertFalse(mail.email_cc or mail.recipient_ids or mail.recipient_cc_ids or mail.attachment_ids)
            self.assertTrue(mail._prepare_outgoing_list())

    def test_access_open_extend_suspend_revoke_and_replay(self):
        delivery = self.delivery()
        enrollment = self.opened(delivery)
        journal = self.env["training.notification"]
        access = journal.search([("enrollment_id", "=", enrollment.id), ("kind", "=", "access")])
        self.assertEqual(len(access), 1)
        enrollment.action_open_access(reason="Replay")
        self.assertEqual(journal.search([("enrollment_id", "=", enrollment.id), ("kind", "=", "access")]), access)
        enrollment.action_extend_access(enrollment.access_end + timedelta(days=2), reason="Fictional extension")
        enrollment.action_suspend_access(reason="Fictional suspension")
        enrollment.action_revoke_access(reason="Fictional revocation")
        access = journal.search([("enrollment_id", "=", enrollment.id), ("kind", "=", "access")])
        self.assertEqual(len(access), 4)
        self.assert_identity(access.mail_id)
        enrollment.action_cancel(reason="Fictional cancellation")
        change = journal.search([("enrollment_id", "=", enrollment.id), ("kind", "=", "change")])
        self.assertEqual(len(change), 1)
        self.assert_identity(change.mail_id)
        with self.assertRaises(AccessError):
            enrollment.with_user(self.portal).action_open_access(reason="Forbidden")

    def test_one_operation_sends_one_message(self):
        # Recette #73: a direct registration journals its request and its confirmation
        # in the same operation; the participant receives one message, both journals stay.
        enrollment = self.opened(self.delivery())
        journals = self.env["training.notification"].search([("enrollment_id", "=", enrollment.id)])
        self.assertGreater(len(journals), 1)
        sent = journals.filtered(lambda j: j.mail_id.state == "outgoing")
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent, journals.sorted("id")[-1])
        grouped = journals - sent
        self.assertEqual(set(grouped.mail_id.mapped("state")), {"cancel"})
        self.assertTrue(all(grouped.mapped("failure")))
        self.assertFalse(sent.failure)

    def test_deleted_journal_takes_its_mail(self):
        # Recette of 23 November 2026: once its journal is gone, nobody could delete the mail.
        enrollment = self.opened(self.delivery())
        journal = self.env["training.notification"].search([("enrollment_id", "=", enrollment.id)], limit=1)
        mail = journal.mail_id
        message = mail.mail_message_id
        self.assertTrue(mail and message)
        journal.with_user(self.env.ref("base.user_admin")).sudo().unlink()
        self.assertFalse(journal.exists() or mail.exists() or message.exists())

    def test_native_mail_cleanup_keeps_the_journal(self):
        # Journals keep their mail as evidence by default, but never block the native
        # cleanup of cancelled mails (conservation configurée, 22 November 2026).
        enrollment = self.opened(self.delivery())
        journal = self.env["training.notification"].search(
            [("enrollment_id", "=", enrollment.id), ("kind", "=", "access")]
        )
        mail = journal.mail_id
        self.assertTrue(mail)
        mail.sudo().write({"state": "cancel"})
        self.env.flush_all()
        self.env.cr.execute("UPDATE mail_mail SET write_date = now() - interval '7 months' WHERE id = %s", [mail.id])
        self.env["mail.mail"].sudo()._gc_canceled_mail_mail()
        self.env.invalidate_all()
        self.assertFalse(mail.exists())
        self.assertTrue(journal.exists())
        self.assertFalse(journal.mail_id)
        enrollment.action_open_access(reason="Replay after cleanup")
        self.assertEqual(
            self.env["training.notification"].search([("enrollment_id", "=", enrollment.id), ("kind", "=", "access")]),
            journal,
        )

    def test_invitations_and_private_learning_use_configured_identity(self):
        delivery, session, enrollment = self.scheduled()
        inv = self.env["training.invitation"].with_user(self.coordinator)
        recipients = self.portal.partner_id | self.portal_b.partner_id
        self.assertEqual(inv._queue(delivery, recipients), 2)
        self.assert_identity(delivery.invitation_ids.mail_id)
        delivery.learning_tutor_id = self.portal_b
        entry = (
            self.env["training.learning.service"]
            .with_user(self.portal)
            ._post(
                enrollment.id, "question", request_key="12345678-1234-4234-8234-123456789abc", body="PRIVATE-CONTENT"
            )
        )
        notice = self.env["training.learning.notice"].search([("entry_id", "=", entry.id)])
        self.assert_identity(notice.mail_id)
        self.assertNotIn("PRIVATE-CONTENT", notice.mail_id.body_html)
        notice.mail_id.write({"state": "exception"})
        self.assertFalse(
            self.env["training.operator.notice"].search([]), "Private learning failures must stay with the tutor"
        )
        self.assertEqual(notice.mail_id.email_to, self.portal_b.partner_id.email)

    def test_attendance_alert_replay_and_assignment_change(self):
        delivery, session, enrollment = self.scheduled()
        presence = self.declare(session, enrollment)
        alerts = self.env["training.operator.notice"]
        first = alerts.search([("source_model", "=", "training.attendance.event"), ("role", "=", "trainer")])
        self.assertEqual(len(first), 1)
        self.assert_identity(first.mail_id)
        self.assertEqual(first.recipient_id, self.portal_b)
        self.assertEqual(first.mail_id.subject, "Attendance to validate")
        self.assertIn("/my/training-sessions/%s/attendance" % session.id, first.mail_id.body_html)
        self.assertEqual(self.declare(session, enrollment), presence)
        self.assertEqual(alerts.search([("role", "=", "trainer")]), first)
        self.assertEqual(alerts._queue(presence.event_ids[-1], "review", "trainer"), first)
        with self.assertRaises(ValidationError):
            session._apply_schedule({"instructor_id": self.portal.partner_id.id}, "Fictional reassignment")
        self.portal_b.active = False
        with self.assertRaises(ValidationError):
            first.mail_id._prepare_outgoing_list()
        with self.assertRaises(AccessError):
            first.with_user(self.portal_b).read(["email"])
        self.assertFalse(delivery.state == "closed")

    def test_invalidation_manager_alert_and_redeclaration(self):
        _, session, enrollment = self.scheduled()
        presence = self.declare(session, enrollment)
        self.review(presence)
        self.service(self.coordinator)._invalidate(
            session.id,
            enrollment.id,
            reason="Fictional invalidation",
            revision=presence.revision,
            definition=self.service()._definition(session),
        )
        alert = self.env["training.operator.notice"].search([("role", "=", "manager")])
        self.assertEqual(len(alert), 1)
        self.assertEqual(alert.mail_id.subject, "Attendance invalidated")
        self.assertNotIn("Fictional invalidation", alert.mail_id.body_html)
        self.assert_identity(alert.mail_id)
        self.declare(session, enrollment)
        newest = self.env["training.operator.notice"].search([("role", "=", "trainer")], order="id desc", limit=1)
        self.assert_identity(newest.mail_id)
        with self.assertRaises(ValidationError):
            alert.mail_id._prepare_outgoing_list()

    def test_review_removes_stale_pending_alert(self):
        _, session, enrollment = self.scheduled()
        presence = self.declare(session, enrollment)
        notice = self.env["training.operator.notice"].search([("role", "=", "trainer")])
        self.review(presence)
        with self.assertRaises(ValidationError):
            notice.mail_id._prepare_outgoing_list()

    def test_failure_alert_manager_revocation_and_no_recursive_alert(self):
        delivery = self.delivery()
        enrollment = self.opened(delivery)
        notice = self.env["training.notification"].search([("enrollment_id", "=", enrollment.id)], limit=1)
        notice.mail_id.write({"state": "exception"})
        alert = self.env["training.operator.notice"].search([("source_model", "=", notice._name)])
        self.assertEqual(len(alert), 1)
        self.assert_identity(alert.mail_id)
        self.assertEqual(alert.recipient_id, self.coordinator)
        self.assertEqual(alert.mail_id.subject, "A training email could not be sent")
        self.assertIn(notice.mail_id.email_to, alert.mail_id.body_html)
        self.assertIn("/odoo/training.delivery/%s" % delivery.id, alert.mail_id.body_html)
        notice.mail_id.write({"state": "exception"})
        self.assertEqual(self.env["training.operator.notice"].search([("source_model", "=", notice._name)]), alert)
        alert.mail_id.write({"state": "exception"})
        self.assertEqual(len(self.env["training.operator.notice"].search([])), 1)
        self.company.training_alert_address = "central@example.invalid"
        with self.assertRaises(ValidationError):
            alert.mail_id._prepare_outgoing_list()
        self.company.training_notification_manager_id = False
        with self.assertRaises(ValidationError):
            alert.mail_id._prepare_outgoing_list()

    def test_configuration_rights_cross_company_and_stale_identity(self):
        with self.assertRaises(AccessError):
            self.company.with_user(self.coordinator).write({"training_notification_template_id": False})
        with self.assertRaises(ValidationError):
            self.company.write({"training_notification_manager_id": self.portal.id})
        with self.assertRaises(ValidationError):
            self.company.write({"training_alert_address": "a@example.invalid,b@example.invalid"})
        enrollment = self.opened(self.delivery())
        notice = self.env["training.notification"].search([("enrollment_id", "=", enrollment.id)], limit=1)
        before = (notice.mail_id.email_from, notice.mail_id.reply_to)
        self.company.training_notification_template_id.write({"email_from": "changed@example.invalid"})
        self.assertTrue(notice.mail_id._prepare_outgoing_list())
        self.assertEqual((notice.mail_id.email_from, notice.mail_id.reply_to), before)
        self.assertFalse(self.other_company.training_notification_template_id)

    def test_native_template_cannot_add_recipients_or_private_attachments(self):
        template = self.company.training_notification_template_id
        attachment = self.env["ir.attachment"].create({"name": "Fictional unwanted", "raw": b"private"})
        template.write(
            {
                "email_to": "unwanted@example.invalid",
                "email_cc": "unwanted@example.invalid",
                "attachment_ids": [(6, 0, attachment.ids)],
                "body_html": "UNWANTED TEMPLATE CONTENT",
                "reply_to": "reply@example.invalid",
            }
        )
        enrollment = self.opened(self.delivery())
        notice = self.env["training.notification"].search([("enrollment_id", "=", enrollment.id)], limit=1)
        self.assertEqual(notice.mail_id.email_to, self.portal.partner_id.email)
        self.assertEqual(notice.mail_id.reply_to, "reply@example.invalid")
        self.assertFalse(notice.mail_id.email_cc or notice.mail_id.attachment_ids)
        self.assertNotIn("UNWANTED", notice.mail_id.body_html)
        self.assertTrue(notice.mail_id._prepare_outgoing_list())
        self.portal.active = False
        with self.assertRaises(ValidationError):
            notice.mail_id._prepare_outgoing_list()

    def test_no_transport_called_when_generating_alerts(self):
        with patch.object(
            type(self.env["ir.mail_server"]), "send_email", side_effect=AssertionError("No transport")
        ) as transport:
            _, session, enrollment = self.scheduled()
            self.declare(session, enrollment)
            self.assertEqual(transport.call_count, 0)


@tagged("post_install", "-at_install")
class TestQualityAlerts(QualityCase):
    def test_private_quality_alert_requires_the_actual_dossier_grant(self):
        from odoo import Command

        self.env.ref("training_management.group_training_coordinator").write(
            {"user_ids": [Command.link(self.quality.id)]}
        )
        self.quality.partner_id.email = "reviewer@example.invalid"
        self.company.write(
            {
                "training_notification_template_id": self.env["mail.template"]
                .create(
                    {
                        "name": "Fictional notification identity",
                        "model_id": self.env["ir.model"]._get_id("res.company"),
                        "email_from": "{{ object.name }} <contact@example.invalid>",
                        "reply_to": "contact@example.invalid",
                    }
                )
                .id,
                "training_notification_manager_id": self.quality.id,
            }
        )
        complaint = self.complaint()
        notice = self.env["training.operator.notice"].search(
            [("source_model", "=", "training.complaint"), ("source_id", "=", complaint.id)]
        )
        self.assertEqual(len(notice), 1)
        self.assertTrue(notice.mail_id._prepare_outgoing_list())
        self.assertNotIn("CONFIDENTIAL", notice.mail_id.body_html)
        self.assertNotIn(complaint.name, notice.mail_id.subject)
        complaint.write({"quality_id": self.other_quality.id})
        with self.assertRaises(ValidationError):
            notice.mail_id._prepare_outgoing_list()


@tagged("post_install", "-at_install")
class TestPublicationFailureAlerts(PublicationCase):
    def setUp(self):
        super().setUp()
        self.company.write(
            {
                "training_notification_template_id": self.env["mail.template"]
                .create(
                    {
                        "name": "Fictional publication alert identity",
                        "model_id": self.env["ir.model"]._get_id("res.company"),
                        "email_from": "contact@example.invalid",
                    }
                )
                .id,
                "training_notification_manager_id": self.coordinator.id,
            }
        )
        self.coordinator.partner_id.email = "manager@example.invalid"

    def publication_alert(self, notice):
        return self.env["training.operator.notice"].search(
            [("source_model", "=", notice._name), ("source_id", "=", notice.id)]
        )

    def test_publication_failure_alert_is_unique_and_follows_source_state(self):
        row, _presence = self.review_request()
        notice = self.env["training.publication.notice"].search([("publication_id", "=", row.id)])
        notice.mail_id.write({"state": "exception"})
        alert = self.publication_alert(notice)
        self.assertEqual(len(alert), 1)
        self.assertEqual(alert.recipient_id, self.coordinator)
        self.assertTrue(alert.mail_id)
        self.assertTrue(alert.mail_id._prepare_outgoing_list())
        self.assertFalse(alert.mail_id.attachment_ids or alert.mail_id.email_cc or alert.mail_id.recipient_ids)
        notice.mail_id.write({"state": "exception"})
        self.assertEqual(self.publication_alert(notice), alert)
        before = self.env["training.operator.notice"].search_count([])
        alert.mail_id.write({"state": "exception"})
        self.assertEqual(self.env["training.operator.notice"].search_count([]), before)
        notice.mail_id.write({"state": "outgoing"})
        self.assertFalse(alert._authorized())
        with self.assertRaises(ValidationError):
            alert.mail_id._prepare_outgoing_list()

    def test_withdrawn_publication_notice_refused_without_aborting_native_send(self):
        row, _presence = self.review_request()
        notice = self.env["training.publication.notice"].search([("publication_id", "=", row.id)])
        row.with_user(self.portal).sudo()._withdraw()
        self.assertFalse(notice._authorized())
        server = type(self.env["ir.mail_server"])
        with (
            patch.object(server, "_disable_send", return_value=False),
            patch.object(server, "_connect__", return_value=MagicMock()),
            patch.object(server, "send_email") as transport,
        ):
            notice.mail_id.with_context(lang="en_US").send(raise_exception=False)
        transport.assert_not_called()
        self.assertEqual(notice.mail_id.state, "exception")
        self.assertIn("authorized recipient", notice.mail_id.failure_reason)
        alert = self.publication_alert(notice)
        self.assertEqual(len(alert), 1)
        self.assertTrue(alert.mail_id)
        self.assertTrue(alert.mail_id._prepare_outgoing_list())
        self.assertEqual(row.state, "withdrawn")
        self.assertFalse(row._public_row())
