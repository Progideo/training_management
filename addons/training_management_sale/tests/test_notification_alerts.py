"""Commercial requests alert only the configured authorized internal manager."""

from email.utils import parseaddr

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from odoo.addons.training_management.tests.test_enrollment import EnrollmentCase


@tagged("post_install", "-at_install")
class TestRequestAlerts(EnrollmentCase):
    def test_acknowledgement_manager_alert_and_revoked_request(self):
        self.env.ref("sales_team.group_sale_salesman_all_leads").write(
            {"user_ids": [Command.link(self.coordinator.id)]}
        )
        self.coordinator.partner_id.email = "manager@example.invalid"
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
        lead = self.env["crm.lead"].create(
            {
                "name": "PRIVATE-REQUEST",
                "company_id": self.company.id,
                "training_request_kind": "group",
                "email_from": "requester@example.invalid",
            }
        )
        ack = self.env["training.request.notice"].search([("lead_id", "=", lead.id)])
        alert = self.env["training.operator.notice"].search(
            [("source_model", "=", "crm.lead"), ("source_id", "=", lead.id)]
        )
        self.assertEqual(len(ack), 1)
        self.assertEqual(len(alert), 1)
        for mail in ack.mail_id | alert.mail_id:
            self.assertEqual(parseaddr(mail.email_from), (self.company.name, "contact@example.invalid"))
            self.assertEqual(mail.reply_to, "contact@example.invalid")
            self.assertFalse(mail.email_cc or mail.recipient_ids or mail.recipient_cc_ids or mail.attachment_ids)
            self.assertTrue(mail._prepare_outgoing_list())
        self.assertNotIn("PRIVATE-REQUEST", ack.mail_id.body_html)
        self.assertEqual(alert.recipient_id, self.coordinator)
        self.assertEqual(self.env["training.operator.notice"]._queue(lead, "request"), alert)
        with self.assertRaises(AccessError):
            alert.with_user(self.portal).read(["source_id"])
        ack.mail_id.write({"state": "exception"})
        failure = self.env["training.operator.notice"].search(
            [("source_model", "=", "training.request.notice"), ("source_id", "=", ack.id)]
        )
        self.assertEqual(len(failure), 1)
        self.assertTrue(failure.mail_id._prepare_outgoing_list())
        self.assertEqual(failure.mail_id.subject, "A training email could not be sent")
        self.assertIn("/odoo/crm.lead/%s" % lead.id, failure.mail_id.body_html)
        lead.active = False
        for mail in ack.mail_id | alert.mail_id | failure.mail_id:
            with self.assertRaises(ValidationError):
                mail._prepare_outgoing_list()

    def test_request_alert_names_the_request_and_opens_it(self):
        # Request of 23 December 2026: the manager understands the alert without opening Odoo.
        self.env["res.lang"]._activate_lang("fr_FR")
        self.env["ir.module.module"]._load_module_terms(
            ["training_management", "training_management_sale"], ["fr_FR"], overwrite=True
        )
        self.env.ref("sales_team.group_sale_salesman_all_leads").write(
            {"user_ids": [Command.link(self.coordinator.id)]}
        )
        self.coordinator.write({"lang": "fr_FR"})
        self.coordinator.partner_id.email = "manager@example.invalid"
        self.company.write(
            {
                "training_notification_template_id": self.env["mail.template"]
                .create(
                    {
                        "name": "Fictional notification identity",
                        "model_id": self.env["ir.model"]._get_id("res.company"),
                        "email_from": "contact@example.invalid",
                    }
                )
                .id,
                "training_notification_manager_id": self.coordinator.id,
            }
        )
        lead = self.env["crm.lead"].create(
            {
                "name": "Fictional request",
                "type": "lead",
                "company_id": self.company.id,
                "training_request_kind": "group",
                "training_request_type": "custom",
                "training_attendee_count": 8,
                "training_date_from": "2027-01-12",
                "training_date_to": "2027-01-14",
                "training_objectives": "Build <b>simple</b> charts " + "x" * 600,
                "partner_name": "Fictional Client",
                "contact_name": "Fictional Requester",
                "email_from": "requester@example.invalid",
                "phone": "0500000000",
            }
        )
        alert = self.env["training.operator.notice"].search(
            [("source_model", "=", "crm.lead"), ("source_id", "=", lead.id)]
        )
        mail = alert.mail_id
        self.assertEqual(mail.subject, "Nouvelle demande de formation (8 participants)")
        for text in (
            "Bonjour",
            "Groupe, Sur mesure",
            "Fictional Client",
            "Fictional Requester",
            "requester@example.invalid",
            "0500000000",
            "12 janvier 2027",
            "Ouvrir la demande",
            "/odoo/crm.lead/%s" % lead.id,
        ):
            self.assertIn(text, mail.body_html)
        # Visitor text is escaped and shortened; the mail stays valid at transport.
        self.assertNotIn("<b>simple</b>", mail.body_html)
        self.assertNotIn("x" * 600, mail.body_html)
        self.assertTrue(mail._prepare_outgoing_list())

    def test_manager_needs_actual_crm_read_rights(self):
        self.coordinator.partner_id.email = "manager@example.invalid"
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
        lead = self.env["crm.lead"].create(
            {
                "name": "Private CRM request",
                "company_id": self.company.id,
                "training_request_kind": "group",
                "email_from": "requester@example.invalid",
            }
        )
        alert = self.env["training.operator.notice"].search(
            [("source_model", "=", "crm.lead"), ("source_id", "=", lead.id)]
        )
        self.assertEqual(len(alert), 1)
        self.assertFalse(alert.mail_id)
        self.assertTrue(alert.failure)
