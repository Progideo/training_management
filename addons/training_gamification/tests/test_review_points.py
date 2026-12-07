"""Public review points: granted at publication only, once per enrollment, withdrawn with the review."""

from odoo.tests import tagged

from odoo.addons.training_management.tests.test_testimonial import PublicationCase


@tagged("post_install", "-at_install")
class TestReviewPoints(PublicationCase):
    def test_review_published_once_and_withdrawn(self):
        admin = self.env.ref("base.user_admin")
        self.env["training.gamification.rule"].with_user(admin).create(
            {
                "name": "Fictional review",
                "event_type": "review_published",
                "points": 10,
                "date_from": "2020-01-01",
                "active": True,
            }
        )
        reconcile = self.env["training.gamification.service"].with_user(admin)._reconcile
        Point = self.env["training.gamification.point"].sudo()
        delivery, session, enrollment = self.scheduled()
        self.review(self.declare(session, enrollment))
        reviews = self.env["training.publication"].with_user(self.portal)

        first = reviews._participant_review(enrollment)
        self.consent(first)
        reconcile()
        self.assertFalse(Point.search([]), "Nothing is granted on submission.")

        self.publish(first)
        reconcile()
        self.assertEqual(Point.search([]).mapped("points"), [10])

        second = reviews._participant_review(enrollment)
        self.consent(second)
        self.publish(second)
        self.assertEqual(first.state, "withdrawn")
        reconcile()
        self.assertEqual(Point.search([]).mapped("points"), [10], "A new version earns nothing more.")

        second.with_user(self.portal).sudo()._withdraw()
        reconcile()
        granted = Point.search([("kind", "=", "grant")])
        self.assertTrue(granted.withdrawn, "Points go when no review remains published.")
        self.assertEqual(sum(Point.search([]).mapped("points")), 0)

        case, _grant = self.case_request()
        self.assertFalse(case.enrollment_id, "A customer case is never tied to a participant's points.")
