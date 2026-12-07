from datetime import datetime
from unittest.mock import patch

from lxml import html

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged

from .test_attendance import AttendanceCase


@tagged("post_install", "-at_install")
class TestCourseReviews(AttendanceCase, HttpCase):
    def test_course_review_requires_own_validated_attendance_and_moderation(self):
        course = self.program.course_id.sudo()
        course.public_catalogue = True
        self.env["website"].search([]).company_id = course.company_id
        moderator = new_test_user(
            self.env,
            login="fictional_course_review_moderator",
            groups="base.group_user,website.group_website_designer",
            company_id=course.company_id.id,
            company_ids=[(6, 0, course.company_id.ids)],
            notification_type="inbox",
        )
        course.company_id.course_review_responsible_id = moderator
        other_company = self.env["res.company"].create({"name": "Fictional other review company"})
        other_moderator = new_test_user(
            self.env,
            login="fictional_other_review_moderator",
            groups="base.group_user,website.group_website_designer",
            company_id=other_company.id,
            company_ids=[(6, 0, other_company.ids)],
        )
        ratings = self.env["rating.rating"]
        domain = [("res_model", "=", "training.course"), ("res_id", "=", course.id)]
        path = f"/formations/catalogue/{course.id}"
        action = path + "/avis"
        delivery, session, enrollment = self.scheduled()
        self.review(self.declare(session, enrollment))
        self.assertFalse(course._course_review_status(self.portal))
        with patch("odoo.fields.Datetime.now", return_value=datetime(2027, 2, 2, 10)):
            delivery.action_start()
            delivery.action_deliver()
            self.assertEqual(course._course_review_status(self.portal), "eligible")
            with self.assertRaises(AccessError):
                course._submit_course_review(self.portal_b, "5", "Unauthorized review", "1")

            # No review is entered on the course page any more (5 December 2026): only verified
            # reviews given from the personal space are shown. The former route is gone.
            self.authenticate(self.portal.login, self.portal.login)
            page = self.url_open(path)
            self.assertIn("no-store", page.headers["Cache-Control"])
            self.assertFalse(html.fromstring(page.content).xpath(f"//form[@action='{action}']"))
            self.assertFalse(html.fromstring(page.content).xpath("//textarea[@name='feedback']"))
            self.assertEqual(self.url_open(action, data={"score": "4"}).status_code, 404)
            with self.assertRaises(ValidationError):
                course._submit_course_review(self.portal, "4", "Fictional course review", "")
            self.assertFalse(ratings.sudo().search_count(domain))
            course._submit_course_review(self.portal, "4", "Fictional course review", "1")
            course._submit_course_review(self.portal, "4", "Fictional course review", "1")

            review = ratings.sudo().search(domain)
            self.assertEqual(len(review), 1)
            self.assertFalse(review.is_public_course_review)
            self.assertFalse(review.access_token)
            self.assertFalse(review.message_id)
            activity = review.activity_search(["training_catalog.activity_course_review"])
            self.assertEqual(len(activity), 1)
            self.assertEqual(activity.user_id, moderator)
            self.assertTrue(
                self.env["mail.notification"]
                .sudo()
                .search_count(
                    [
                        ("res_partner_id", "=", moderator.partner_id.id),
                        ("mail_message_id.model", "=", "rating.rating"),
                        ("mail_message_id.res_id", "=", review.id),
                        ("notification_type", "=", "inbox"),
                    ]
                )
            )
            self.assertFalse(ratings.with_user(self.coordinator).search(domain))
            self.assertFalse(ratings.with_user(other_moderator).search(domain))
            with self.assertRaises(AccessError):
                review.with_user(other_moderator).write({"is_public_course_review": True})
            with self.assertRaises(AccessError):
                review.with_user(self.coordinator).write({"is_public_course_review": True})
            with self.assertRaises(AccessError):
                ratings.with_user(moderator).create(
                    {
                        "res_model_id": self.env["ir.model"]._get_id("training.course"),
                        "res_id": course.id,
                        "consumed": True,
                        "rating": 5,
                    }
                )

            self.authenticate(None, None)
            self.assertNotIn("Fictional course review", self.url_open(path).text)
            review.with_user(moderator).action_approve_course_review()
            self.assertFalse(review.activity_search(["training_catalog.activity_course_review"]))
            self.assertEqual(review.course_review_moderator_id, moderator)
            self.assertTrue(review.course_review_moderated_at)
            self.assertNotIn("Fictional course review", self.url_open(path).text, "only verified reviews are shown")
            review.with_user(moderator).action_reject_course_review()
            self.assertNotIn("Fictional course review", self.url_open(path).text)

    def test_rejecting_a_pending_review_closes_the_activity(self):
        course = self.program.course_id.sudo()
        course.public_catalogue = True
        moderator = new_test_user(
            self.env,
            login="fictional_rejection_moderator",
            groups="base.group_user,website.group_website_designer",
            company_id=course.company_id.id,
            company_ids=[(6, 0, course.company_id.ids)],
            notification_type="inbox",
        )
        course.company_id.course_review_responsible_id = moderator
        delivery, session, enrollment = self.scheduled()
        self.review(self.declare(session, enrollment))
        with patch("odoo.fields.Datetime.now", return_value=datetime(2027, 2, 2, 10)):
            delivery.action_start()
            delivery.action_deliver()
            course._submit_course_review(self.portal, "3", "Fictional rejected review", "1")
            review = (
                self.env["rating.rating"]
                .sudo()
                .search([("res_model", "=", "training.course"), ("res_id", "=", course.id)])
            )
            self.assertEqual(review.activity_search(["training_catalog.activity_course_review"]).user_id, moderator)
            review.with_user(moderator).action_reject_course_review()
            self.assertFalse(review.activity_search(["training_catalog.activity_course_review"]))
            self.assertEqual(course._course_review_status(self.portal), "not_published")
            self.assertFalse(course._public_reviews())
