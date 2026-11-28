"""Activities defined on the training are copied once into each new delivery."""

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .test_enrollment import EnrollmentCase


@tagged("post_install", "-at_install")
class TestCourseActivities(EnrollmentCase):
    def templates(self):
        Template = self.env["training.course.activity"].with_user(self.coordinator)
        read = Template.create(
            {"course_id": self.course.id, "sequence": 1, "name": "Fictional reading", "instructions": "Read it"}
        )
        work = Template.create(
            {
                "course_id": self.course.id,
                "sequence": 2,
                "name": "Fictional exercise",
                "criterion": "submission",
                "due_days": 7,
                "dependency_ids": [(6, 0, read.ids)],
            }
        )
        return read, work

    def test_templates_are_copied_into_new_deliveries_only(self):
        before = self.delivery()
        read, work = self.templates()
        delivery = self.delivery()
        activities = delivery.learning_activity_ids.sorted("sequence")
        self.assertEqual(activities.mapped("name"), ["Fictional reading", "Fictional exercise"])
        self.assertEqual(activities.mapped("criterion"), ["declaration", "submission"])
        self.assertEqual(activities[1].due_days, 7)
        self.assertEqual(activities[1].dependency_ids, activities[0])
        self.assertEqual(activities[0].instructions, "Read it")
        self.assertFalse(before.learning_activity_ids, "existing deliveries are not changed")
        # Later template changes do not alter deliveries already created.
        work.with_user(self.coordinator).name = "Renamed template"
        self.assertEqual(activities[1].name, "Fictional exercise")
        # The copy is adapted on the delivery without touching the template.
        activities[0].with_user(self.coordinator).name = "Adapted reading"
        self.assertEqual(read.name, "Fictional reading")

    def test_only_coordinators_manage_templates(self):
        with self.assertRaises((AccessError, ValidationError)):
            self.env["training.course.activity"].with_user(self.reader).create(
                {"course_id": self.course.id, "name": "Forbidden"}
            )

    def test_template_dependencies_are_checked(self):
        read, work = self.templates()
        with self.assertRaises(ValidationError):
            read.with_user(self.coordinator).dependency_ids = [(6, 0, work.ids)]
        read.with_user(self.coordinator).optional = True
        with self.assertRaises(ValidationError):
            work.with_user(self.coordinator).write({"optional": False, "dependency_ids": [(6, 0, read.ids)]})
