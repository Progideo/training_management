"""PRE01–03 under restricted identities, including native binary routes."""

import base64
from io import BytesIO

from PIL import Image, ImageDraw

from datetime import datetime, timedelta
from unittest.mock import patch

from lxml import html

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, HttpCase, new_test_user, tagged
from odoo.tools.binary import BinaryBytes
from odoo.tools.misc import limited_field_access_token

from .test_material import MaterialCase, PDF


class AttendanceCase(MaterialCase):
    def setUp(self):
        super().setUp()
        clock = patch("odoo.fields.Datetime.now", return_value=datetime(2027, 1, 4, 11))
        clock.start()
        self.addCleanup(clock.stop)
        # New portal confirmations reuse a drawing explicitly saved by each owner.
        output = BytesIO()
        image = Image.new("RGB", (160, 60), "white")
        ImageDraw.Draw(image).line((10, 40, 120, 10), fill="black", width=3)
        image.save(output, format="PNG")
        self.signature_png = base64.b64encode(output.getvalue()).decode()
        for owner in (self.portal, self.portal_b):
            self.env["training.attendance.signature"].with_user(owner)._save_drawing(self.signature_png, 0)

    def scheduled(self, mode="mixed", instructor=None):
        delivery = self.delivery(kind="session", start_at="2027-01-01", end_at="2027-02-01", timezone="UTC")
        delivery.attendance_mode = mode
        session = self.scheduled_session(delivery)
        session.write({"end_hour": 11, "instructor_id": (instructor or self.portal_b.partner_id).id})
        delivery.action_confirm(conflict_reason="Fictional overlapping fixture")
        with patch("odoo.fields.Datetime.now", return_value=session.start_at):
            enrollment = self.opened(delivery)
        return delivery, session, enrollment

    def service(self, user=None):
        return self.env["training.attendance.service"].with_user(user or self.portal)

    def declare(self, session, enrollment, start=30, end=120):
        return self.service()._declare(
            enrollment.id, session.id, start, end, accepted=True, definition=self.service()._definition(session)
        )

    def review(self, presence, **values):
        return self.service(self.portal_b)._review(
            presence.session_id.id,
            presence.enrollment_id.id,
            30,
            120,
            revision=presence.revision,
            **values,
            definition=self.service()._definition(presence.session_id),
        )

    def paper(self, session, enrollment, **values):
        return self.service(self.coordinator)._review(
            session.id,
            enrollment.id,
            0,
            120,
            paper=True,
            reason="Fictional signed paper",
            data=PDF,
            filename="signed.pdf",
            **values,
            definition=self.service()._definition(session),
        )


@tagged("post_install", "-at_install")
class TestAttendanceControl(AttendanceCase):
    def setUp(self):
        super().setUp()
        self.replacement = new_test_user(self.env, login="s07_replacement", groups="base.group_portal")

    def declared(self, mode="electronic"):
        _, session, enrollment = self.scheduled(mode=mode)
        key = self.service()._periods(session)[0]["key"]
        patcher = patch("odoo.fields.Datetime.now", return_value=session.end_at)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.service()._declare(
            enrollment.id,
            session.id,
            0,
            0,
            accepted=True,
            definition=self.service()._definition(session),
            period_key=key,
        )
        presence = (
            self.env["training.attendance"]
            .sudo()
            .search([("session_id", "=", session.id), ("enrollment_id", "=", enrollment.id)])
        )
        return session, enrollment, presence, key

    def validate(self, user, session, enrollment, presence, key):
        return self.service(user)._review(
            session.id,
            enrollment.id,
            0,
            0,
            revision=presence.revision,
            period_key=key,
            definition=self.service()._definition(session),
        )

    def fallback(self, session, enrollment, presence, key, user=None, **values):
        return self.service(user or self.coordinator)._review(
            session.id,
            enrollment.id,
            0,
            0,
            fallback=True,
            reason=values.pop("reason", "Trainer unavailable, no replacement"),
            data=values.pop("data", PDF),
            filename="evidence.pdf",
            revision=presence.revision,
            period_key=key,
            definition=self.service()._definition(session),
            **values,
        )

    def test_replacement_validates_and_previous_trainer_can_no_longer(self):
        session, enrollment, presence, key = self.declared()
        instructor = session.instructor_id
        definition = self.service()._definition(session)
        row = self.service(self.coordinator)._delegate(session.id, self.replacement.partner_id.id, "Trainer ill")
        self.assertEqual(row.previous_partner_id, instructor)
        self.assertEqual(row.actor_id, self.coordinator)
        self.assertEqual(session.instructor_id, instructor)
        self.assertEqual(self.service()._definition(session), definition)
        with self.assertRaises(AccessError):
            self.validate(self.portal_b, session, enrollment, presence, key)
        self.validate(self.replacement, session, enrollment, presence, key)
        self.assertEqual(presence.state, "validated")
        self.assertGreater(presence.minutes, 0)
        self.assertEqual(presence.event_ids.filtered(lambda e: e.kind == "validation").actor_id, self.replacement)
        self.assertEqual(len(presence.event_ids.filtered(lambda e: e.kind == "declaration")), 1)

    def test_reassignment_rules_and_evidence_immutability(self):
        session, _enrollment, _presence, _key = self.declared()
        service = self.service(self.coordinator)
        with self.assertRaises(ValidationError):
            service._delegate(session.id, self.replacement.partner_id.id, "  ")
        with self.assertRaises(ValidationError):
            service._delegate(session.id, self.env["res.partner"].create({"name": "No account"}).id, "Trainer ill")
        with self.assertRaises(ValidationError):
            service._delegate(session.id, self.portal.partner_id.id, "Trainer ill")
        with self.assertRaises(AccessError):
            self.service(self.replacement)._delegate(session.id, self.replacement.partner_id.id, "Self service")
        row = service._delegate(session.id, self.replacement.partner_id.id, "Trainer ill")
        self.assertEqual(service._delegate(session.id, self.replacement.partner_id.id, "Again"), row)
        with self.assertRaises(AccessError):
            row.write({"reason": "Rewritten"})
        with self.assertRaises(AccessError):
            self.env["training.attendance.delegation"].create({"session_id": session.id, "reason": "Forged"})

    def test_coordinator_fallback_needs_reason_evidence_and_stays_exceptional(self):
        session, enrollment, presence, key = self.declared()
        with self.assertRaises(ValidationError):
            self.fallback(session, enrollment, presence, key, reason=" ")
        with self.assertRaises(ValidationError):
            self.fallback(session, enrollment, presence, key, data=b"")
        with self.assertRaises(AccessError):
            self.fallback(session, enrollment, presence, key, user=self.portal_b)
        self.fallback(session, enrollment, presence, key)
        self.assertEqual(presence.state, "validated")
        self.assertGreater(presence.minutes, 0)
        self.assertEqual(presence.event_ids[-1:].kind, "correction")
        self.assertEqual(presence.event_ids[-1:].actor_id, self.coordinator)
        with self.assertRaises(ValidationError):
            self.fallback(session, enrollment, presence, key)

    def test_fallback_without_declaration_can_only_record_an_absence(self):
        _, session, enrollment = self.scheduled(mode="electronic")
        key = self.service()._periods(session)[0]["key"]
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            with self.assertRaises(ValidationError):
                self.service(self.coordinator)._review(
                    session.id,
                    enrollment.id,
                    0,
                    0,
                    fallback=True,
                    reason="Trainer unavailable",
                    data=PDF,
                    filename="evidence.pdf",
                    period_key=key,
                    definition=self.service()._definition(session),
                )

    def test_replacement_finds_session_and_former_trainer_keeps_reading(self):
        session, _enrollment, _presence, _key = self.declared()
        self.service(self.coordinator)._delegate(session.id, self.replacement.partner_id.id, "Trainer ill")
        delegated = self.env["training.session"]._delegated_session_ids
        self.assertIn(session.id, delegated(self.replacement.partner_id))
        self.assertTrue(self.env["training.portal.navigation"].with_user(self.replacement)._links()["sessions"])
        dashboard = self.env["training.dashboard.service"].with_user(self.replacement)
        self.assertEqual(dashboard._delivery(session.delivery_id.id), session.delivery_id.sudo())
        self.assertEqual(dashboard._sessions(session.delivery_id.sudo()), session.sudo())
        self.service(self.coordinator)._delegate(session.id, self.portal_b.partner_id.id, "Trainer back")
        self.assertNotIn(session.id, delegated(self.replacement.partner_id))


@tagged("post_install", "-at_install")
class TestAttendance(AttendanceCase):
    def test_session_created_with_a_mode_sets_the_training_mode(self):
        """Former callers give the mode with the session: the training takes it."""
        delivery = self.delivery(kind="session", start_at="2027-01-01", end_at="2027-02-01", timezone="UTC")
        session = (
            self.env["training.session"]
            .with_user(self.coordinator)
            .create(
                {
                    "name": "Fictional former mode session",
                    "delivery_id": delivery.id,
                    "instructor_id": self.portal_b.partner_id.id,
                    "mode": "remote",
                    "meeting_url": "https://example.invalid/room",
                    "start_date": "2027-01-04",
                    "end_date": "2027-01-04",
                    "start_hour": 9,
                    "end_hour": 12,
                    "attendance_mode": "paper",
                }
            )
        )
        self.assertEqual(delivery.attendance_mode, "paper")
        self.assertEqual(session.attendance_mode, "paper")

    def test_partial_declaration_review_and_duplicate_do_not_double_minutes(self):
        _, session, enrollment = self.scheduled()
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            presence = self.declare(session, enrollment)
            self.assertEqual(presence.minutes, 0)
            original = presence.event_ids
            self.assertEqual(original.actor_id, self.portal)
            self.assertEqual(original.occurred_at, session.end_at)
            self.assertEqual(original.wording, session.attendance_wording)
            self.assertEqual(self.declare(session, enrollment), presence)
            self.assertEqual(len(presence.event_ids), 1)
            self.review(presence)
            self.assertEqual(presence.minutes, 90)
            self.assertEqual(presence.late_minutes, 30)
            self.paper(session, enrollment, revision=presence.revision)
            self.assertEqual(presence.minutes, 90)
            self.assertEqual(len(presence.event_ids), 3)

            with Form(
                self.env["training.attendance.edit"]
                .with_user(self.coordinator)
                .with_context(default_session_id=session.id, default_filename="check.pdf")
            ) as form:
                form.enrollment_id = enrollment
                form.operation = "correction"
                form.reason = "Fictional correction through native assistant"
                form.data = BinaryBytes(PDF)
                self.assertEqual(form.halfday, "legacy")
                form.absent = True
            wizard = form.record
            self.assertEqual(wizard.revision, presence.revision)
            wizard.action_apply()
            self.assertEqual(presence.minutes, 0)
            self.assertEqual(original, presence.event_ids[:1])
            with self.assertRaises(ValidationError):
                self.declare(session, enrollment, 0, 120)
            with self.assertRaises(ValidationError):
                self.review(presence)

    def test_correcting_a_historical_presence_keeps_its_interval(self):
        """TM-031: the assistant no longer offers a duration; a correction keeps the recorded one."""
        _, session, enrollment = self.scheduled()
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            presence = self.declare(session, enrollment)
            self.review(presence)
            self.assertEqual(presence.minutes, 90)
            with Form(
                self.env["training.attendance.edit"]
                .with_user(self.coordinator)
                .with_context(default_session_id=session.id, default_filename="check.pdf")
            ) as form:
                form.enrollment_id = enrollment
                form.operation = "correction"
                form.reason = "Fictional evidence added to a historical presence"
                form.data = BinaryBytes(PDF)
                self.assertEqual(form.halfday, "legacy")
            form.record.action_apply()
            self.assertEqual(presence.minutes, 90)

    def test_window_anomaly_requires_explanation_and_keeps_server_time(self):
        """C06 supersedes the old window: late signatures retain their real timestamp."""
        _, session, enrollment = self.scheduled()
        late = session.end_at + timedelta(hours=4)
        with patch("odoo.fields.Datetime.now", return_value=late):
            presence = self.declare(session, enrollment)
            self.assertEqual(presence.state, "pending")
            self.assertEqual(presence.event_ids.occurred_at, late)
            self.review(presence)
            self.assertEqual(presence.state, "validated")
            self.assertFalse(presence.event_ids[:1].anomaly)
        _, second, second_enrollment = self.scheduled()
        with patch("odoo.fields.Datetime.now", return_value=second.end_at + timedelta(minutes=30)):
            timely = self.declare(second, second_enrollment)
            self.assertEqual(timely.state, "pending")
            self.assertFalse(timely.event_ids.anomaly)

    def invalidate(self, presence, user=None, reason="Fictional wrong interval", **values):
        return self.service(user or self.portal_b)._invalidate(
            presence.session_id.id,
            presence.enrollment_id.id,
            reason=reason,
            revision=presence.revision,
            definition=self.service()._definition(presence.session_id),
            **values,
        )

    def test_invalidation_keeps_history_and_requires_new_signature(self):
        _, session, enrollment = self.scheduled()
        presence = self.declare(session, enrollment)
        self.review(presence)
        original = presence.event_ids
        original_values = original.read(["kind", "actor_id", "occurred_at", "start_at", "end_at", "after"])
        old_revision = presence.revision
        self.invalidate(presence)
        self.assertEqual(presence.state, "invalidated")
        self.assertEqual(presence.minutes, 0)
        self.assertFalse(presence.absent)
        decision = presence.event_ids[-1:]
        self.assertEqual(decision.actor_id, self.portal_b)
        self.assertEqual(decision.reason, "Fictional wrong interval")
        self.assertEqual(decision.before, original[-1:].after)
        self.assertEqual(
            original.read(["kind", "actor_id", "occurred_at", "start_at", "end_at", "after"]), original_values
        )
        with self.assertRaises(ValidationError):
            self.service(self.portal_b)._invalidate(
                session.id,
                enrollment.id,
                reason="Stale",
                revision=old_revision,
                definition=self.service()._definition(session),
            )
        self.invalidate(presence)
        self.assertEqual(len(presence.event_ids), 3)
        with self.assertRaises(ValidationError):
            self.review(presence)
        self.declare(session, enrollment, 30, 110)
        self.service(self.portal_b)._review(
            session.id,
            enrollment.id,
            30,
            110,
            revision=presence.revision,
            definition=self.service()._definition(session),
        )
        self.assertEqual(presence.minutes, 80)
        self.assertEqual(len(presence.event_ids), 5)
        self.assertEqual(presence.event_ids[:2], original)
        with self.assertRaises(AccessError):
            decision.write({"reason": "overwrite"})
        with self.assertRaises(ValidationError):
            decision.unlink()

    def test_invalidation_permissions_reason_and_native_coordinator_assistant(self):
        _, session, enrollment = self.scheduled()
        presence = self.declare(session, enrollment)
        for user in (self.portal, self.reader, self.internal):
            with self.assertRaises(AccessError):
                self.invalidate(presence, user=user)
        with self.assertRaises(ValidationError):
            self.invalidate(presence, reason="  ")
        with Form(
            self.env["training.attendance.edit"].with_user(self.coordinator).with_context(default_session_id=session.id)
        ) as form:
            form.enrollment_id = enrollment
            form.operation = "invalidation"
            form.reason = "Fictional organizer check"
        form.record.action_apply()
        self.assertEqual(presence.state, "invalidated")
        self.assertEqual(presence.event_ids[-1:].actor_id, self.coordinator)
        _, foreign_session, _ = self.scheduled(instructor=self.portal.partner_id)
        with self.assertRaises(AccessError):
            self.service(self.portal_b)._invalidate(
                foreign_session.id,
                enrollment.id,
                reason="Wrong assignment",
                definition=self.service()._definition(foreign_session),
            )
        self.coordinator.write(
            {"company_id": self.other_company.id, "company_ids": [Command.set(self.other_company.ids)]}
        )
        with self.assertRaises(AccessError):
            self.invalidate(presence, user=self.coordinator)

    def test_late_signature_keeps_access_guards_and_closure_blocks_mutation(self):
        delivery, session, enrollment = self.scheduled()
        with patch("odoo.fields.Datetime.now", return_value=enrollment.access_end + timedelta(days=400)):
            with self.assertRaises(AccessError):
                self.declare(session, enrollment)
        presence = self.declare(session, enrollment)
        delivery.action_start()
        delivery.action_deliver()
        self.review(presence)
        delivery.action_close(reason="Fictional final closure")
        original = presence.event_ids
        with self.assertRaises(AccessError):
            self.declare(session, enrollment)
        for user in (self.portal_b, self.coordinator):
            with self.assertRaises(ValidationError):
                self.invalidate(presence, user=user)
        self.assertEqual(presence.event_ids, original)

    def test_interval_bounds_elapsed_time_nonfinite_and_acceptance(self):
        _, session, enrollment = self.scheduled()
        with patch("odoo.fields.Datetime.now", return_value=session.start_at + timedelta(minutes=60)):
            for start, end in ((0, 120), (-1, 30), (30, 30), (40, 30), (0, "nan"), ("inf", 30), (0, 121)):
                with self.assertRaises(ValidationError):
                    self.declare(session, enrollment, start, end)
            with self.assertRaises(ValidationError):
                self.service()._declare(enrollment.id, session.id, 0, 30)
            presence = self.declare(session, enrollment, 0, 30)
            with self.assertRaises(ValidationError):
                self.review(presence)

    def test_paper_then_distinct_trainer_and_justified_correction_preserve_provenance(self):
        _, session, enrollment = self.scheduled("paper")
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            with self.assertRaises(AccessError):
                self.declare(session, enrollment)
            presence = self.paper(session, enrollment)
            original = presence.event_ids
            self.assertEqual(original.data.content, PDF)
            self.assertEqual(presence.minutes, 0)
            self.review(presence)
            review = presence.event_ids[-1:]
            with self.assertRaises(ValidationError):
                self.service(self.coordinator)._review(
                    session.id,
                    enrollment.id,
                    60,
                    120,
                    correction=True,
                    revision=presence.revision,
                    reason="Missing evidence",
                    definition=self.service()._definition(session),
                )
            self.service(self.coordinator)._review(
                session.id,
                enrollment.id,
                60,
                120,
                correction=True,
                revision=presence.revision,
                reason="Fictional corrected interval",
                data=PDF + b" corrected",
                filename="proof.pdf",
                definition=self.service()._definition(session),
            )
            self.assertEqual(presence.minutes, 60)
            self.assertEqual(presence.event_ids[-1:].before, review.after)
            self.assertEqual(original.data.content, PDF)
            self.assertEqual(len(presence.event_ids), 3)

    def test_absence_without_declaration_and_stale_trainer_submission(self):
        _, session, enrollment = self.scheduled()
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            self.service(self.portal_b)._review(
                session.id, enrollment.id, 0, 0, absent=True, definition=self.service()._definition(session)
            )
            presence = self.env["training.attendance"].search([("session_id", "=", session.id)])
            self.assertTrue(presence.absent)
            self.assertEqual(presence.minutes, 0)
            with self.assertRaises(ValidationError):
                self.service(self.portal_b)._review(
                    session.id, enrollment.id, 0, 120, revision=0, definition=self.service()._definition(session)
                )

    def test_permissions_cross_session_reassignment_revocation_and_company(self):
        delivery, session, enrollment = self.scheduled()
        other_delivery, other_session, other_enrollment = self.scheduled()
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            for user in (self.portal_b, self.reader, self.internal):
                with self.assertRaises(AccessError):
                    self.service(user)._declare(enrollment.id, session.id, 0, 120, accepted=True)
            with self.assertRaises(AccessError):
                self.service()._declare(enrollment.id, other_session.id, 0, 120, accepted=True)
            presence = self.declare(session, enrollment)
            for user in (self.portal, self.reader, self.internal, self.coordinator):
                with self.assertRaises(AccessError):
                    self.service(user)._review(
                        session.id,
                        enrollment.id,
                        0,
                        120,
                        revision=presence.revision,
                        definition=self.service()._definition(session),
                    )
            enrollment.action_suspend_access(reason="Fictional suspension")
            with self.assertRaises(AccessError):
                self.declare(session, enrollment)
            # Current instructor identity is rechecked; no session-wide bearer grant.
            session.invalidate_recordset()
            self.portal_b.write(
                {"company_id": self.other_company.id, "company_ids": [Command.set(self.other_company.ids)]}
            )
            with self.assertRaises(AccessError):
                self.review(presence)
            self.assertNotEqual(delivery, other_delivery)
            self.assertNotEqual(enrollment, other_enrollment)

    def test_immutable_api_context_defaults_and_private_evidence(self):
        _, session, enrollment = self.scheduled()
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            service = self.service().with_context(
                default_actor_id=self.coordinator.id, default_occurred_at="2000-01-01", default_data="stolen"
            )
            presence = service._declare(
                enrollment.id, session.id, 30, 120, accepted=True, definition=service._definition(session)
            )
            event = presence.event_ids
            self.assertEqual(event.actor_id, self.portal)
            self.assertEqual(event.occurred_at, session.end_at)
            self.assertFalse(event.data)
            for record in (presence, event):
                with self.assertRaises(AccessError):
                    record.write({})
                with self.assertRaises(AccessError):
                    record.copy()
                with self.assertRaises(ValidationError):
                    record.unlink()
                for user in (self.portal, self.portal_b, self.reader, self.internal):
                    with self.assertRaises(AccessError):
                        record.with_user(user).read()
            with self.assertRaises(AccessError):
                self.env["training.attendance.event"].create({})
            with self.assertRaises(ValidationError):
                session.delivery_id.attendance_mode = "paper"
            with self.assertRaises(ValidationError):
                self.env["ir.attachment"].create(
                    {"name": "leak", "res_model": event._name, "res_id": event.id, "raw": PDF, "public": True}
                )

    def test_native_configuration_and_paper_assistant(self):
        delivery = self.delivery(kind="session", start_at="2027-01-01", end_at="2027-02-01", timezone="UTC")
        with Form(
            self.env["training.session.edit"].with_user(self.coordinator).with_context(default_delivery_id=delivery.id)
        ) as form:
            form.name = "Fictional S07 session"
            form.mode = "remote"
            form.meeting_url = "https://example.invalid/room"
            # Default range: first day of the delivery, 9:00 to 17:00.
        form.record.action_apply()
        # The collection mode belongs to the training; its sessions follow it.
        delivery.attendance_mode = "mixed"
        self.assertEqual(delivery.session_ids.attendance_mode, "mixed")

    def test_paper_import_rejects_a_rescheduled_session(self):
        _, session, enrollment = self.scheduled()
        with Form(
            self.env["training.attendance.edit"]
            .with_user(self.coordinator)
            .with_context(default_session_id=session.id, default_filename="signed.pdf")
        ) as form:
            form.enrollment_id = enrollment
            form.data = BinaryBytes(PDF)
            form.reason = "Fictional signed paper"
        session._apply_schedule({"start_hour": 8.5}, reason="Fictional schedule change")
        with self.assertRaisesRegex(ValidationError, "session or confirmation text changed"):
            form.record.action_apply()
        self.assertFalse(self.env["training.attendance"].search([("session_id", "=", session.id)]))

    def test_trainer_self_validation_and_current_assignment(self):
        _, session, enrollment = self.scheduled(instructor=self.portal.partner_id)
        presence = self.declare(session, enrollment)
        with self.assertRaises(AccessError):
            self.service()._review(
                session.id,
                enrollment.id,
                30,
                120,
                revision=presence.revision,
                definition=self.service()._definition(session),
            )
        _, other_session, _ = self.scheduled()
        self.assertTrue(self.service(self.portal_b)._session(other_session.id))
        other_session._apply_schedule(
            {"instructor_id": self.coordinator.partner_id.id}, reason="Fictional reassignment"
        )
        with self.assertRaises(AccessError):
            self.service(self.portal_b)._session(other_session.id)

    def test_foreign_company_cannot_read_or_download_paper(self):
        _, session, enrollment = self.scheduled()
        presence = self.paper(session, enrollment)
        other = new_test_user(
            self.env,
            login="s07_foreign_coordinator",
            groups="training_management.group_training_coordinator",
            company_id=self.other_company.id,
            company_ids=[Command.set(self.other_company.ids)],
        )
        for record in (presence, presence.event_ids):
            with self.assertRaises(AccessError):
                record.with_user(other).read()
        policy = self.env["training.document.policy"].with_user(other)
        self.assertFalse(policy._can_read(presence.event_ids))
        self.assertTrue(self.env["training.document.policy"].with_user(self.coordinator)._can_read(presence.event_ids))

    def test_draft_evidence_follows_company_rights_and_cannot_become_an_attachment(self):
        _, session, enrollment = self.scheduled()
        wizard = (
            self.env["training.attendance.edit"]
            .with_user(self.coordinator)
            .create(
                {
                    "session_id": session.id,
                    "enrollment_id": enrollment.id,
                    "reason": "Fictional draft",
                    "data": BinaryBytes(PDF),
                    "filename": "draft.pdf",
                }
            )
        )
        policy = self.env["training.document.policy"].with_user(self.coordinator)
        self.assertTrue(policy._can_read(wizard))
        with self.assertRaises(ValidationError):
            self.env["ir.attachment"].create(
                {"name": "draft.pdf", "res_model": wizard._name, "res_id": wizard.id, "raw": PDF, "public": True}
            )
        self.coordinator.write(
            {"company_id": self.other_company.id, "company_ids": [Command.set(self.other_company.ids)]}
        )
        with self.assertRaises(AccessError):
            wizard.read(["data"])
        self.assertFalse(policy._can_read(wizard))

    def test_draft_cannot_link_an_enrollment_from_another_company(self):
        _, session, _ = self.scheduled()
        course = self.env["training.course"].create(
            {"name": "Fictional foreign course", "company_id": self.other_company.id}
        )
        course.category_id = self.env["training.category"].create(
            {"name": "Fictional foreign category", "company_id": self.other_company.id}
        )
        program = self.program.copy({"course_id": course.id, "version": "R61-B"})
        program.action_validate()
        delivery = self.env["training.delivery"].create(
            {
                "name": "Fictional foreign delivery",
                "company_id": self.other_company.id,
                "program_id": program.id,
                "kind": "autonomous",
                "access_policy": "duration",
                "access_days": 2,
            }
        )
        enrollment = self.env["training.enrollment"].create(
            {"delivery_id": delivery.id, "participant_id": self.customer.id, "free_reason": "Fictional invitation"}
        )
        with self.assertRaises(UserError):
            self.env["training.attendance.edit"].with_user(self.coordinator).create(
                {
                    "session_id": session.id,
                    "enrollment_id": enrollment.id,
                    "reason": "Fictional foreign link",
                    "data": BinaryBytes(PDF),
                    "filename": "draft.pdf",
                }
            )


@tagged("post_install", "-at_install")
class TestAttendanceHttp(AttendanceCase, HttpCase):
    def test_http_invalidation_resigning_and_access_guards(self):
        delivery, session, enrollment = self.scheduled()
        presence = self.declare(session, enrollment)
        self.review(presence)
        reviewer = self.service(self.portal_b)
        reviewer._invalidate(
            session.id,
            enrollment.id,
            reason="Fictional wrong attendance",
            revision=presence.revision,
            definition=reviewer._definition(session),
        )
        self.env.invalidate_all()
        self.assertEqual(presence.state, "invalidated")
        self.assertEqual(presence.minutes, 0)
        self.authenticate(self.portal.login, self.portal.login)
        path = f"/my/trainings/{enrollment.id}/attendance"
        page = html.fromstring(self.url_open(path).content)
        expected_absence = (
            "Je confirme mon absence pour cette demi-journée."
            if page.get("lang", "en").startswith("fr")
            else "I confirm that I was absent for this half-day."
        )
        self.assertEqual(page.xpath("//span[@class='tm_attendance_wording']/@data-absent"), [expected_absence])
        payload = {item.get("name"): item.get("value", "") for item in page.xpath("//form//input[@name]")}
        payload.update(attendance="present", accepted="yes", drawing=self.signature_png)
        self.assertEqual(self.url_open(path, data=payload).status_code, 200)
        self.env.invalidate_all()
        self.assertEqual(len(presence.event_ids.filtered(lambda e: e.kind == "declaration")), 1)
        halfdays = self.env["training.attendance"].search(
            [("enrollment_id", "=", enrollment.id), ("period_key", "!=", "legacy")]
        )
        self.assertEqual(len(halfdays.event_ids.filtered(lambda e: e.kind == "declaration")), 1)
        enrollment.action_suspend_access(reason="Fictional restricted access")
        self.assertEqual(self.url_open(path).status_code, 404)
        self.assertEqual(self.url_open(path, data=payload).status_code, 404)

    def test_confirmation_rejects_a_rescheduled_session(self):
        _, session, enrollment = self.scheduled()
        self.authenticate(self.portal.login, self.portal.login)
        path = f"/my/trainings/{enrollment.id}/attendance"
        form = html.fromstring(self.url_open(path).content).xpath("//form[@method='post']")[0]
        payload = {item.get("name"): item.get("value", "") for item in form.xpath(".//input[@type='hidden']")}
        payload.update(accepted="yes", attendance="present", drawing=self.signature_png)
        session._apply_schedule({"start_hour": 8.5}, reason="Fictional schedule change")
        response = self.url_open(path, data=payload)
        self.env.invalidate_all()
        self.assertFalse(self.env["training.attendance"].search([("session_id", "=", session.id)]))
        french = html.fromstring(response.content).get("lang", "en").startswith("fr")
        expected = (
            "La séance ou le texte de confirmation a changé. Rechargez puis confirmez les informations affichées."
            if french
            else "The session or confirmation text changed. Reload and confirm the displayed information."
        )
        self.assertIn(expected, html.fromstring(response.content).text_content())

    def test_confirmation_rejects_a_changed_session_definition(self):
        _, session, enrollment = self.scheduled()
        self.authenticate(self.portal.login, self.portal.login)
        path = f"/my/trainings/{enrollment.id}/attendance"
        response = self.url_open(path)
        form = html.fromstring(response.content).xpath("//form[@method='post']")[0]
        payload = {item.get("name"): item.get("value", "") for item in form.xpath(".//input[@type='hidden']")}
        payload.update(accepted="yes", attendance="present", drawing=self.signature_png)
        session._apply_schedule(
            {"attendance_wording": "Fictional changed confirmation text"}, reason="Fictional text change"
        )
        response = self.url_open(path, data=payload)
        self.assertEqual(response.status_code, 200)
        self.env.invalidate_all()
        self.assertFalse(self.env["training.attendance"].search([("session_id", "=", session.id)]))
        self.assertIn("alert-danger", response.text)
        page = html.fromstring(response.content)
        payload["definition"] = page.xpath("//input[@name='definition']/@value")[0]
        response = self.url_open(path, data=payload)
        self.assertEqual(response.status_code, 200)
        self.env.invalidate_all()
        presence = self.env["training.attendance"].search([("session_id", "=", session.id)])
        self.assertEqual(presence.event_ids.wording, "Fictional changed confirmation text")

    def test_signed_paper_absence_remains_selected_for_trainer_review(self):
        """A paper absence stays an absence when the trainer signs the sheet of the single grid."""
        delivery, session, enrollment = self.scheduled("paper")
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            self.paper(session, enrollment, absent=True, period_key=self.service()._periods(session)[0]["key"])
        self.authenticate(self.portal_b.login, self.portal_b.login)
        path = f"/my/training-dashboard/{delivery.id}/attendance"
        page = html.fromstring(self.url_open(path).content)
        csrf = page.xpath("//section[@id='attendance-sheet']//input[@name='csrf_token']/@value")[0]
        payload = {"csrf_token": csrf, "drawing": self.signature_png, "accepted": "yes"}
        self.assertEqual(self.url_open(path, data=payload).status_code, 200)
        self.env.invalidate_all()
        presence = self.env["training.attendance"].search([("session_id", "=", session.id)])
        self.assertTrue(presence.absent)
        self.assertEqual(presence.minutes, 0)

    def test_draft_evidence_token_never_replaces_current_authorization(self):
        _, session, enrollment = self.scheduled()
        wizard = (
            self.env["training.attendance.edit"]
            .with_user(self.coordinator)
            .create(
                {
                    "session_id": session.id,
                    "enrollment_id": enrollment.id,
                    "reason": "Fictional signed sheet",
                    "data": BinaryBytes(PDF),
                    "filename": "draft.pdf",
                }
            )
        )
        token = limited_field_access_token(wizard, "data", scope="binary")
        url = f"/web/content/{wizard._name}/{wizard.id}/data?access_token={token}"
        self.authenticate(None, None)
        self.assertEqual(self.url_open(url).status_code, 404)
        self.authenticate(self.portal.login, self.portal.login)
        self.assertEqual(self.url_open(url).status_code, 404)
        self.authenticate(self.coordinator.login, self.coordinator.login)
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, PDF)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertTrue(response.headers["Content-Disposition"].startswith("attachment"))
        peer = new_test_user(
            self.env, login="r61_peer_coordinator", groups="training_management.group_training_coordinator"
        )
        self.authenticate(peer.login, peer.login)
        self.assertEqual(self.url_open(url).status_code, 404)
        self.coordinator.write(
            {"group_ids": [Command.unlink(self.env.ref("training_management.group_training_coordinator").id)]}
        )
        self.authenticate(self.coordinator.login, self.coordinator.login)
        self.assertEqual(self.url_open(url).status_code, 404)

    def test_review_errors_preserve_the_trainers_interval_and_comment(self):
        """The former review form is gone: it leads to the grid and changes nothing."""
        delivery, session, enrollment = self.scheduled()
        presence = self.declare(session, enrollment)
        self.authenticate(self.portal_b.login, self.portal_b.login)
        path = f"/my/training-sessions/{session.id}/attendance"
        response = self.url_open(path, allow_redirects=False)
        self.assertIn(response.status_code, (301, 302, 303))
        self.assertIn(f"/my/training-dashboard/{delivery.id}/attendance", response.headers["Location"])
        grid = html.fromstring(self.url_open(f"/my/training-dashboard/{delivery.id}/attendance").content)
        csrf = grid.xpath("//input[@name='csrf_token']/@value")[0]
        response = self.url_open(path, data={"csrf_token": csrf, "attendance": "absent", "reason": "Fictional"})
        self.assertNotEqual(response.status_code, 200)
        self.env.invalidate_all()
        self.assertFalse(presence.absent)

    def test_trainer_can_record_an_absence_from_an_empty_native_form(self):
        """« Noter absent » in the panel of a cell without signature."""
        delivery, session, enrollment = self.scheduled("electronic")
        self.authenticate(self.portal_b.login, self.portal_b.login)
        path = f"/my/training-dashboard/{delivery.id}/attendance"
        page = html.fromstring(self.url_open(path).content)
        form = page.xpath("//form[input[@name='operation'][@value='absent']]")[0]
        payload = {item.get("name"): item.get("value", "") for item in form.xpath(".//input[@name]")}
        self.assertEqual(payload["enrollment_id"], str(enrollment.id))
        self.assertEqual(self.url_open(path, data=payload).status_code, 200)
        self.env.invalidate_all()
        presence = self.env["training.attendance"].search([("session_id", "=", session.id)])
        self.assertTrue(presence.absent)
        self.assertEqual(presence.minutes, 0)
        self.assertEqual(presence.state, "validated")

    def test_native_http_scope_csrf_and_evidence_tokens(self):
        _, session, enrollment = self.scheduled()
        with patch("odoo.fields.Datetime.now", return_value=session.end_at):
            presence = self.paper(session, enrollment, period_key=self.service()._periods(session)[0]["key"])
        event = presence.event_ids
        path = f"/my/trainings/{enrollment.id}/attendance"
        self.authenticate(self.portal.login, self.portal.login)
        response = self.url_open(path)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertIn("Fictional mixed session", response.text)
        document = html.fromstring(response.content)
        self.assertTrue(document.xpath("//input[@name='csrf_token']"))
        response = self.url_open(path, data={"session_id": session.id, "accepted": "yes", "start": 0, "end": 120})
        self.assertEqual(response.status_code, 400)
        csrf = document.xpath("//input[@name='csrf_token']/@value")[0]
        definition = document.xpath("//input[@name='definition']/@value")[0]
        response = self.url_open(
            path,
            data={
                "csrf_token": csrf,
                "drawing": self.signature_png,
                "definition": definition,
                "session_id": session.id,
                "accepted": "yes",
                "period_key": presence.period_key,
                "attendance": "present",
            },
        )
        self.assertEqual(response.status_code, 200)
        french = html.fromstring(response.content).get("lang", "en").startswith("fr")
        expected = (
            "Présence signée. Le formateur la confirmera."
            if french
            else "Attendance signed. The trainer will confirm it."
        )
        self.assertIn(expected, html.fromstring(response.content).text_content())
        self.env.invalidate_all()
        token = limited_field_access_token(event, "data", scope="binary")
        url = f"/web/content/{event._name}/{event.id}/data?access_token={token}"
        self.assertEqual(self.url_open(url).status_code, 404)
        self.authenticate(self.portal_b.login, self.portal_b.login)
        self.assertEqual(self.url_open(path).status_code, 404)
        trainer_path = f"/my/training-dashboard/{session.delivery_id.id}/attendance"
        response = self.url_open(trainer_path)
        self.assertEqual(response.status_code, 200)
        csrf = html.fromstring(response.content).xpath(
            "//section[@id='attendance-sheet']//input[@name='csrf_token']/@value"
        )[0]
        response = self.url_open(
            trainer_path, data={"csrf_token": csrf, "drawing": self.signature_png, "accepted": "yes"}
        )
        self.assertEqual(response.status_code, 200)
        self.env.invalidate_all()
        self.assertEqual(presence.minutes, 120)
        self.assertEqual(self.url_open(url).status_code, 404)
        self.authenticate(self.coordinator.login, self.coordinator.login)
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, PDF)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertTrue(response.headers["Content-Disposition"].startswith("attachment"))
