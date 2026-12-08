from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAdminMenus(TransactionCase):
    """UX review of 8 December 2026: menus by phase and optional tutoring."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.coordinator = cls.env["res.users"].create(
            {
                "name": "Fictional menu coordinator",
                "login": "fictional-menu-coordinator",
                "group_ids": [(6, 0, [cls.env.ref("training_management.group_training_coordinator").id])],
            }
        )

    def _visible(self, xmlid):
        menu = self.env.ref(xmlid)
        self.env.invalidate_all()
        return menu.id in self.env["ir.ui.menu"].with_user(self.coordinator)._visible_menu_ids()

    def test_menus_follow_the_life_cycle(self):
        ref = self.env.ref
        self.assertEqual(
            ref("training_management.menu_training_deliveries").parent_id,
            ref("training_management.menu_training_organisation"),
        )
        self.assertEqual(
            ref("training_management.menu_training_allocations").parent_id,
            ref("training_management.menu_training_commercial"),
        )
        self.assertEqual(
            ref("training_management.menu_training_closure").parent_id,
            ref("training_management.menu_training_pedagogy"),
        )
        self.assertEqual(
            ref("training_management.menu_training_export_audit").parent_id,
            ref("training_management.menu_training_technical"),
        )
        self.assertFalse(ref("training_catalog.menu_catalog_root").active)
        action = ref("training_management.action_training_courses")
        form_id = dict((mode, view_id) for view_id, mode in action.views)["form"]
        self.assertEqual(form_id, ref("training_catalog.view_training_course_form").id)

    def test_tutoring_option_hides_its_menus(self):
        slots = "training_management.menu_tutoring_slots"
        self.assertTrue(self._visible(slots))
        self.env["res.config.settings"].create({"group_training_tutoring": False}).execute()
        self.assertFalse(self._visible(slots))
        self.assertTrue(self._visible("training_management.menu_training_deliveries"))
        self.env["res.config.settings"].create({"group_training_tutoring": True}).execute()
        self.assertTrue(self._visible(slots))


@tagged("post_install", "-at_install")
class TestSessionFormAndDashboard(TransactionCase):
    """Lots 3 and 4: session form counters, Actions menu and work queues."""

    def test_session_form_by_phase(self):
        coordinator = self.env["res.users"].create(
            {
                "name": "Fictional form coordinator",
                "login": "fictional-form-coordinator",
                "group_ids": [(6, 0, [self.env.ref("training_management.group_training_coordinator").id])],
            }
        )
        arch = self.env["training.delivery"].with_user(coordinator).get_view(view_type="form")["arch"]
        for page in ("participants", "planning", "preparation", "contents", "evaluation_quality", "commercial"):
            self.assertIn('name="%s"' % page, arch)
        bindings = self.env["ir.actions.actions"].with_user(coordinator).get_bindings("training.delivery")["action"]
        names = {self.env["ir.actions.server"].browse(b["id"]).get_external_id().get(b["id"]) for b in bindings}
        for xmlid in ("action_delivery_change_dates", "action_delivery_cancel", "action_delivery_confirm_exception"):
            self.assertIn("training_management." + xmlid, names)

    def test_work_queues_count_and_open_records(self):
        queues = self.env["training.work.queue"].search([])
        self.assertEqual(len(queues), 11)
        requests = self.env.ref("training_management.queue_enrollment_requests")
        expected = self.env["training.enrollment"].search_count([("state", "=", "requested")])
        self.assertEqual(requests.pending_count, expected)
        action = requests.action_open()
        self.assertEqual(action["res_model"], "training.enrollment")
        internal = self.env["res.users"].create(
            {
                "name": "Fictional internal user",
                "login": "fictional-queue-internal",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        self.assertFalse(self.env["training.work.queue"].with_user(internal).search([]))


@tagged("post_install", "-at_install")
class TestSecondaryForms(TransactionCase):
    """Lot 5: enrollment next step and secondary form actions."""

    def test_secondary_forms_actions_and_next_step(self):
        user = self.env["res.users"].create(
            {
                "name": "Fictional quality coordinator",
                "login": "fictional-quality-coordinator",
                "group_ids": [
                    (4, self.env.ref("training_management.group_training_coordinator").id),
                    (4, self.env.ref("training_management.group_training_quality").id),
                ],
            }
        )
        bindings = {
            model: {
                self.env["ir.actions.server"].browse(b["id"]).get_external_id().get(b["id"])
                for b in self.env["ir.actions.actions"].with_user(user).get_bindings(model).get("action", [])
            }
            for model in ("training.complaint", "training.closure", "training.program.version")
        }
        self.assertIn("training_management.action_complaint_export_proof", bindings["training.complaint"])
        self.assertIn("training_management.action_closure_export_internal", bindings["training.closure"])
        enrollment = self.env["training.enrollment"].search([("state", "=", "requested")], limit=1)
        if enrollment:
            self.assertTrue(enrollment.next_step)
