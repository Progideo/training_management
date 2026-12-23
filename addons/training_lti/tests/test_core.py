from odoo.tests import TransactionCase, tagged
from .. import protocol


@tagged("post_install", "-at_install")
class TestD00Core(TransactionCase):
    def test_route_scope(self):
        replay = self.env["training.lti.replay"]
        for src in ("el", "tm", "tm_tutor"):
            login, msg = replay._issue("fixture", route=("session", src, 10, 20))
            self.assertEqual(tuple(replay._locate("session", login, msg)), (src, 10, 20))
            with self.assertRaises(protocol.Refused):
                replay._locate("other", login, msg)

    def _fixture(self):
        from odoo.tests import new_test_user

        self.admin = new_test_user(self.env, login="move_admin", groups="training_lti.group_lti_admin")
        self.reader = new_test_user(self.env, login="move_reader", groups="training_lti.group_lti_support")
        issuer = self.env["training.lti.issuer"].with_user(self.admin).create({"origin": "https://issuer.example.org"})
        self.tool = (
            self.env["training.lti.tool"]
            .with_user(self.admin)
            .create(
                dict(
                    name="Test",
                    issuer_id=issuer.id,
                    client_id="demo",
                    login_url="https://a.example.org/login",
                    redirects="https://a.example.org/launch",
                )
            )
        )
        self.deps = (
            self.env["training.lti.deployment"]
            .with_user(self.admin)
            .create(
                [
                    dict(
                        name=k,
                        tool_id=self.tool.id,
                        deployment_id=k,
                        target="https://a.example.org/" + k,
                        enabled=k == "one",
                    )
                    for k in ("one", "two")
                ]
            )
        )
        self.move = self._draft()

    def _draft(self):
        action = self.tool.action_prepare_move()
        move = self.env["training.lti.move"].with_user(self.admin).browse(action["res_id"])
        move.write(
            dict(
                reason="Déménagement",
                login="https://b.example.org/open",
                redirects="https://b.example.org/return",
                targets="one https://b.example.org/a\ntwo https://b.example.org/b",
            )
        )
        return move

    def test_move_roundtrip(self):
        from odoo.exceptions import ValidationError

        self._fixture()
        rev = self.tool.address_revision
        self.move.action_review()
        self.tool.write({"enabled": True})
        with self.assertRaises(ValidationError):
            self.move.action_apply()
        self.tool.write({"enabled": False})
        self.move.action_apply()
        self.assertEqual(self.deps.mapped("target"), ["https://b.example.org/a", "https://b.example.org/b"])
        self.assertEqual(self.deps.mapped("enabled"), [True, False])
        self.assertFalse(self.tool.enabled)
        self.assertEqual(self.move.applied_by.id, self.admin.id)
        self.move.action_restore()
        self.assertEqual(self.deps.mapped("target"), ["https://a.example.org/one", "https://a.example.org/two"])
        self.assertEqual(self.tool.login_url, self.move.old_login)
        self.assertEqual(self.tool.redirects, self.move.old_redirects)
        self.assertNotIn(self.tool.address_revision, (rev, self.move.after_revision))
        with self.assertRaises(ValidationError):
            self.move.action_restore()

    def test_move_permissions(self):
        from odoo.exceptions import AccessError, ValidationError

        self._fixture()
        with self.assertRaises(AccessError):
            self.tool.with_user(self.reader).action_prepare_move()
        with self.assertRaises(AccessError):
            self.tool.sudo().action_prepare_move()
        with self.assertRaises(AccessError):
            self.move.create({"state": "done"})
        with self.assertRaises(AccessError):
            self.move.write({"old_targets": "fake"})
        with self.assertRaises(ValidationError):
            self.tool.write({"login_url": self.move.login})
        with self.assertRaises(ValidationError):
            self.deps.write({"target": self.move.login})
        self.move.action_review()
        with self.assertRaises(ValidationError):
            self.move.write({"reason": "altéré"})
        with self.assertRaises(AccessError):
            self.move.with_user(self.reader).action_apply()

    def test_move_stale(self):
        from odoo.exceptions import ValidationError

        self._fixture()
        other = self._draft()
        other.action_review()
        self.move.action_review()
        self.move.action_apply()
        self.move.action_restore()
        with self.assertRaises(ValidationError):
            other.action_apply()
        third = self._draft()
        third.action_review()
        self.deps.create(
            dict(name="three", tool_id=self.tool.id, deployment_id="three", target="https://a.example.org/three")
        )
        with self.assertRaises(ValidationError):
            third.action_apply()

    def test_move_atomic(self):
        from unittest.mock import patch
        from odoo.exceptions import ValidationError

        self._fixture()
        valid = self.move.targets
        self.move.write({"targets": valid.splitlines()[0]})
        with self.assertRaises(ValidationError):
            self.move.action_review()
        self.move.write({"targets": valid})
        self.move.action_review()
        model = type(self.deps)
        original = model._move_target

        def fail_second(dep, target):
            if dep.deployment_id == "two":
                raise RuntimeError("second")
            return original(dep, target)

        with patch.object(model, "_move_target", fail_second):
            with self.assertRaisesRegex(RuntimeError, "second"):
                self.move.action_apply()
        self.assertEqual(self.move.state, "ready")
        self.assertEqual(self.tool.login_url, self.move.old_login)
        self.assertEqual(self.deps[0].target, "https://a.example.org/one")
