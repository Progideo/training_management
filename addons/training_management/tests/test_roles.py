"""Training Management roles: one Administrator with every right, complementary roles that add up."""

from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestTrainingRoles(TransactionCase):
    def test_administrator_has_every_training_right(self):
        admin = self.env.ref("training_management.group_training_manager")
        for xmlid in (
            "training_management.group_training_reader",
            "training_management.group_training_coordinator",
            "training_management.group_training_quality",
            "training_management.group_training_supervisor",
            "training_management.group_training_publication_moderator",
        ):
            self.assertIn(self.env.ref(xmlid), admin.all_implied_ids, xmlid)

    def test_complementary_roles_keep_the_main_role(self):
        main = self.env.ref("training_management.privilege_training")
        for xmlid in (
            "training_management.group_training_supervisor",
            "training_management.group_training_publication_moderator",
        ):
            # Each one is its own line of the user form: choosing it never replaces the main role.
            self.assertNotEqual(self.env.ref(xmlid).privilege_id, main, xmlid)
        user = new_test_user(
            self.env,
            login="roles_coordinator_moderator",
            groups="training_management.group_training_coordinator,"
            "training_management.group_training_publication_moderator,"
            "training_management.group_training_supervisor",
        )
        self.assertTrue(user.has_group("training_management.group_training_coordinator"))
        self.assertTrue(user.has_group("training_management.group_training_publication_moderator"))
        self.assertTrue(user.has_group("training_management.group_training_supervisor"))
