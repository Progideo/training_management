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
