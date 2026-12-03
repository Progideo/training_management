"""Signed half-days: snapshot preservation, role boundaries and actual portal tables."""

import base64
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from lxml import html
from PIL import Image, ImageDraw

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged

from .test_attendance import AttendanceCase
from .test_material import PDF
from ..controllers.attendance_matrix import attendance_matrix
from ..controllers.attendance_portal import AttendancePortal


@tagged("post_install", "-at_install")
class TestAttendanceSignatures(AttendanceCase, HttpCase):
    def test_redeclaration_after_invalidation_is_pending_in_native_and_portal(self):
        _, session, enrollment = self.scheduled()
        self.sign(session, enrollment)
        presence = self.env["training.attendance"].search([("enrollment_id", "=", enrollment.id)])
        reviewer = self.service(self.portal_b)
        reviewer._sign_review(
            session.id,
            enrollment.id,
            0,
            0,
            signature_version=1,
            period_key=presence.period_key,
            revision=presence.revision,
            definition=reviewer._definition(session),
        )
        original = presence.event_ids.read(["kind", "occurred_at", "actor_id", "signature_digest"])
        reviewer._invalidate(
            session.id,
            enrollment.id,
            reason="Fictional new declaration required",
            revision=presence.revision,
            period_key=presence.period_key,
            definition=reviewer._definition(session),
        )
        self.assertEqual(presence.state, "invalidated")
        self.sign(session, enrollment)
        self.assertEqual(presence.state, "pending")
        self.assertEqual(presence.minutes, 0)
        self.assertEqual(presence.event_ids[:2].read(list(original[0])), original)
        language = self.env["website"].search([], limit=1).default_lang_id.code or self.portal_b.lang
        self.portal_b.lang = language
        states = dict(presence.with_context(lang=language).fields_get(["state"])["state"]["selection"])
        self.authenticate(self.portal_b.login, self.portal_b.login)
        response = self.url_open(f"/my/training-sessions/{session.id}/attendance")
        self.assertEqual(response.status_code, 200)
        tree = html.fromstring(response.content)
        summaries = tree.xpath("//details/summary/text()")
        self.assertTrue(any(states["pending"] in text for text in summaries), summaries)
        self.assertFalse(any(states["invalidated"] in text for text in summaries), summaries)

    def sign(self, session, enrollment, **values):
        return self.service()._sign_halfday(
            enrollment.id,
            self.service()._periods(session)[0]["key"],
            signature_version=1,
            accepted=True,
            definition=self.service()._day_definition(session),
            **values,
        )

    def test_snapshot_replacement_deletion_and_stale_confirmation(self):
        _, session, enrollment = self.scheduled()
        self.sign(session, enrollment)
        presence = self.env["training.attendance"].search([("enrollment_id", "=", enrollment.id)])
        declaration = presence.event_ids
        original = declaration.read(["signature", "signature_digest", "signature_version", "actor_id", "wording"])
        self.service(self.portal_b)._sign_review(
            session.id,
            enrollment.id,
            0,
            0,
            signature_version=1,
            period_key=presence.period_key,
            revision=presence.revision,
            definition=self.service()._definition(session),
        )
        self.assertEqual(presence.minutes, 120)
        self.assertEqual(presence.event_ids[-1:].signature_version, 1)
        self.assertTrue(presence.event_ids[-1:].wording)
        personal = self.env["training.attendance.signature"].with_user(self.portal)
        personal._save_drawing(self.signature_png, 1)
        personal._save_drawing(False, 2)
        self.assertFalse(personal._current().drawing)
        self.assertEqual(declaration.read(list(original[0].keys())), original)
        with self.assertRaises(ValidationError):
            self.sign(session, enrollment)
        with self.assertRaises(AccessError):
            personal.search([])
        with self.assertRaises(AccessError):
            declaration.with_user(self.portal).write({"signature": False})

    def test_invalid_png_and_missing_signature_never_create_attendance(self):
        _, session, enrollment = self.scheduled()
        personal = self.env["training.attendance.signature"].with_user(self.portal)
        for value in ("bad", base64.b64encode(b"<svg/> ").decode()):
            with self.assertRaises(ValidationError):
                personal._save_drawing(value, 1)
        personal._save_drawing(False, 1)
        with self.assertRaises(ValidationError):
            self.sign(session, enrollment)
        self.assertFalse(self.env["training.attendance"].search([("enrollment_id", "=", enrollment.id)]))

    def test_table_signature_before_review_and_private_image_scope(self):
        delivery, session, enrollment = self.scheduled()
        self.sign(session, enrollment)
        event = self.env["training.attendance"].search([("enrollment_id", "=", enrollment.id)]).event_ids
        path = f"/my/training-attendance-signature/{event.id}"
        self.authenticate(self.portal.login, self.portal.login)
        page = self.url_open(f"/my/trainings/{enrollment.id}/attendance")
        self.assertEqual(page.status_code, 200)
        tree = html.fromstring(page.content)
        # Signed, waiting for the trainer: the image stays on the session review page.
        self.assertTrue(tree.xpath("//img[contains(@class,'o_training_attendance_own_signature')]"))
        response = self.url_open(path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, bytes(event.signature))
        self.assertIn("no-store", response.headers["Cache-Control"])
        outsider = new_test_user(self.env, login="signature_outsider", groups="base.group_portal")
        self.authenticate(outsider.login, outsider.login)
        self.assertEqual(self.url_open(path).status_code, 404)
        self.assertEqual(self.url_open(f"/my/training-dashboard/{delivery.id}/attendance").status_code, 404)
        self.authenticate(self.portal_b.login, self.portal_b.login)
        self.assertEqual(self.url_open(path).status_code, 200)
        self.assertEqual(self.url_open(f"/my/training-dashboard/{delivery.id}/attendance").status_code, 200)
        self.assertNotEqual(
            self.url_open(f"/web/content/training.attendance.event/{event.id}/signature").status_code, 200
        )
        enrollment.action_suspend_access(reason="Fictional revoked access")
        self.authenticate(self.portal.login, self.portal.login)
        self.assertEqual(self.url_open(path).status_code, 404)

    def test_trainer_signs_the_sheet_once_with_a_fresh_signature(self):
        delivery, session, enrollment = self.scheduled()
        self.sign(session, enrollment)
        presence = self.env["training.attendance"].search([("enrollment_id", "=", enrollment.id)])
        self.assertEqual(presence.state, "pending")
        self.authenticate(self.portal.login, self.portal.login)
        sign_page = html.fromstring(self.url_open(f"/my/trainings/{enrollment.id}/attendance").content)
        self.assertTrue(sign_page.xpath("//img[contains(@class,'o_training_attendance_own_signature')]"))
        self.authenticate(self.portal_b.login, self.portal_b.login)
        path = f"/my/training-dashboard/{delivery.id}/attendance"
        tree = html.fromstring(self.url_open(path).content)
        form = tree.xpath("//section[@id='attendance-sheet']//form")
        self.assertEqual(len(form), 1, "the trainer signs the sheet from the last half-day on")
        payload = {"csrf_token": form[0].xpath(".//input[@name='csrf_token']/@value")[0], "drawing": ""}
        response = self.url_open(path, data={**payload, "accepted": "yes"})
        self.assertIn("alert-danger", response.text, "a fresh drawing is required")
        self.assertEqual(presence.state, "pending")
        response = self.url_open(path, data={**payload, "drawing": self.signature_png})
        self.assertIn("alert-danger", response.text, "the certification is required")
        response = self.url_open(path, data={**payload, "drawing": self.signature_png, "accepted": "yes"})
        self.assertEqual(response.status_code, 200)
        self.env.invalidate_all()
        self.assertEqual(presence.state, "validated")
        review = presence.event_ids.filtered(lambda e: e.kind == "validation")
        self.assertTrue(review.signature)
        self.assertEqual(review.signature_version, 0, "a fresh signature, not the saved drawing")
        tree = html.fromstring(response.content)
        self.assertTrue(tree.xpath("//div[contains(@class,'o_training_attendance_signed')]/img"))
        self.assertTrue(tree.xpath("//span[contains(@class,'o_training_attendance_signed_ok')]"))
        self.assertFalse(tree.xpath("//section[@id='attendance-sheet']//form"), "nothing left to confirm")

    def test_each_half_day_takes_a_fresh_drawing_never_the_saved_one(self):
        _, session, enrollment = self.scheduled()
        key = self.service()._periods(session)[0]["key"]
        definition = self.service()._day_definition(session)
        with self.assertRaises(ValidationError):
            self.service()._sign_halfday(enrollment.id, key, drawing="", accepted=True, definition=definition)
        saved = self.env["training.attendance.signature"].sudo().search([("user_id", "=", self.portal.id)])
        before = (bytes(saved.drawing), saved.version)
        image = Image.new("RGBA", (200, 60), (255, 255, 255, 0))
        ImageDraw.Draw(image).line([(10, 50), (60, 10), (120, 50), (190, 10)], fill=(0, 0, 0, 255), width=4)
        output = BytesIO()
        image.save(output, format="PNG")
        fresh = base64.b64encode(output.getvalue()).decode()
        self.service()._sign_halfday(enrollment.id, key, drawing=fresh, accepted=True, definition=definition)
        event = self.env["training.attendance"].search([("enrollment_id", "=", enrollment.id)]).event_ids
        self.assertEqual(event.kind, "declaration")
        self.assertNotEqual(bytes(event.signature), before[0], "the saved drawing is not reused")
        self.assertEqual(event.signature_version, 0)
        saved.invalidate_recordset()
        self.assertEqual((bytes(saved.drawing), saved.version), before, "the saved drawing is left untouched")

    def test_paper_sheet_entered_once_after_the_training_without_signature(self):
        delivery, session, enrollment = self.scheduled()
        key = self.service()._periods(session)[0]["key"]
        marks = {(session.id, enrollment.id, key): False}
        paper = self.service(self.portal_b)
        with patch("odoo.fields.Datetime.now", return_value=session.start_at):
            with self.assertRaises(ValidationError):
                paper._record_paper_sheet(delivery.id, marks, PDF, "sheet.pdf")
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            with self.assertRaises(AccessError):
                self.service()._record_paper_sheet(delivery.id, marks, PDF, "sheet.pdf")
            with self.assertRaises(ValidationError):
                paper._record_paper_sheet(delivery.id, marks, b"", "")
            self.assertEqual(paper._record_paper_sheet(delivery.id, marks, PDF, "sheet.pdf"), 1)
            presence = self.env["training.attendance"].search([("enrollment_id", "=", enrollment.id)])
            self.assertEqual(presence.state, "validated")
            self.assertEqual(presence.event_ids.mapped("kind"), ["paper", "validation"])
            self.assertFalse(presence.event_ids.filtered("signature"), "the sheet carries the signatures")
            self.assertEqual(paper._record_paper_sheet(delivery.id, marks, PDF, "sheet.pdf"), 0, "entered once")

    def test_paper_sheet_keeps_half_days_signed_online(self):
        delivery, session, enrollment = self.scheduled()
        self.sign(session, enrollment)
        key = self.service()._periods(session)[0]["key"]
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            count = self.service(self.portal_b)._record_paper_sheet(
                delivery.id, {(session.id, enrollment.id, key): True}, PDF, "sheet.pdf"
            )
        self.assertEqual(count, 0)
        presence = self.env["training.attendance"].search([("enrollment_id", "=", enrollment.id)])
        self.assertEqual(presence.state, "pending")
        self.assertEqual(presence.event_ids.mapped("kind"), ["declaration"])

    def test_supervisor_read_only_and_assignment_removal(self):
        delivery, session, enrollment = self.scheduled()
        self.sign(session, enrollment)
        supervisor = new_test_user(
            self.env,
            login="signature_supervisor",
            groups="base.group_user,training_management.group_training_supervisor",
        )
        delivery.write({"evaluation_supervisor_ids": [Command.link(supervisor.id)]})
        self.authenticate(supervisor.login, supervisor.login)
        path = f"/my/training-dashboard/{delivery.id}/attendance"
        response = self.url_open(path)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(html.fromstring(response.content).xpath("//form[@method='post']"))
        self.assertEqual(self.url_open(f"/my/training-sessions/{session.id}/attendance").status_code, 404)
        delivery.write({"evaluation_supervisor_ids": [Command.clear()]})
        self.assertEqual(self.url_open(path).status_code, 404)

    def test_partial_matrix_has_real_duration_and_no_invented_afternoon(self):
        delivery, session, enrollment = self.scheduled()
        second = (
            self.env["training.session"]
            .with_user(self.coordinator)
            ._create_scheduled(
                [
                    {
                        "name": "Fictional second morning session",
                        "delivery_id": delivery.id,
                        "instructor_id": self.portal_b.partner_id.id,
                        "mode": "remote",
                        "meeting_url": "https://example.invalid/second",
                        "start_date": "2027-01-04",
                        "end_date": "2027-01-04",
                        "start_hour": 11,
                        "end_hour": 12,
                    }
                ],
                reason="Fictional additional morning session",
            )
        )
        with patch("odoo.fields.Datetime.now", return_value=second.end_at):
            service = self.service()
            service._sign_halfday(
                enrollment.id,
                "2027-01-04-am",
                signature_version=1,
                accepted=True,
                definition=service._day_definition(session | second),
            )
            presence = self.env["training.attendance"].search([("session_id", "=", session.id)])
            self.service(self.portal_b)._sign_review(
                session.id,
                enrollment.id,
                0,
                0,
                signature_version=1,
                period_key=presence.period_key,
                revision=presence.revision,
                definition=service._definition(session),
            )
            current = SimpleNamespace(env=self.env(user=self.portal))
            with (
                patch("odoo.addons.training_management.controllers.attendance_portal.request", current),
                patch("odoo.addons.training_management.controllers.attendance_matrix.request", current),
            ):
                rows = AttendancePortal()._all_rows(session | second, enrollment)
                matrix = attendance_matrix(rows, view="all")
                morning, afternoon = matrix["lines"][0]["cells"]
                self.assertEqual(morning["code"], "partial")
                self.assertIn("1/2", morning["label"])
                self.assertEqual(morning["minutes"], 120)
                self.assertEqual(len(morning["signatures"]), 1)
                self.assertEqual(afternoon["code"], "none")

    def test_signature_page_csrf_version_and_deletion(self):
        self.authenticate(self.portal.login, self.portal.login)
        path = "/my/training-signature"
        response = self.url_open(path)
        self.assertEqual(response.status_code, 200)
        tree = html.fromstring(response.content)
        payload = {i.get("name"): i.get("value", "") for i in tree.xpath("//form//input[@type='hidden']")}
        response = self.url_open(path, data={**payload, "operation": "delete", "accepted": "yes"})
        self.assertEqual(response.status_code, 200)
        self.env.invalidate_all()
        self.assertFalse(self.env["training.attendance.signature"].with_user(self.portal)._current().drawing)

        response = self.url_open(
            path, data={**payload, "operation": "save", "accepted": "yes", "drawing": self.signature_png}
        )
        self.assertIn("alert-danger", response.text)
        self.assertFalse(self.env["training.attendance.signature"].with_user(self.portal)._current().drawing)

    def test_first_signature_uses_rendered_zero_version_and_survives_reload(self):
        path = "/my/training-signature"
        for existing_empty_profile in (False, True):
            user = new_test_user(
                self.env, login=f"first_signature_{existing_empty_profile}", groups="base.group_portal"
            )
            personal = self.env["training.attendance.signature"].with_user(user)
            if existing_empty_profile:
                personal._current(lock=True)
            self.authenticate(user.login, user.login)
            response = self.url_open(path)
            tree = html.fromstring(response.content)
            payload = {i.get("name"): i.get("value", "") for i in tree.xpath("//form//input[@type='hidden']")}
            self.assertEqual(payload["version"], "0")
            response = self.url_open(
                path, data={**payload, "operation": "save", "accepted": "yes", "drawing": self.signature_png}
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn("saved=1", response.url)
            self.env.invalidate_all()
            saved = personal._current()
            self.assertEqual(saved.version, 1)
            original = bytes(saved.drawing)
            page = self.url_open(path)
            self.assertTrue(html.fromstring(page.content).xpath("//img[@src='/my/training-signature/image']"))
            self.assertEqual(self.url_open(path + "/image").content, original)
            stale = self.url_open(
                path, data={**payload, "operation": "save", "accepted": "yes", "drawing": self.signature_png}
            )
            self.assertIn("alert-danger", stale.text)
            self.env.invalidate_all()
            self.assertEqual(personal._current().version, 1)
            self.assertEqual(bytes(personal._current().drawing), original)
