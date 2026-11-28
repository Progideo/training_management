"""Learning activities defined once on a training and copied into each new delivery."""

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .training_evaluation import COORDINATOR

TEMPLATE_CRITERIA = [
    ("declaration", "Declared Consultation"),
    ("submission", "Exercise Submission"),
    ("validation", "Tutor Validation"),
]


class TrainingCourseActivity(models.Model):
    _name = "training.course.activity"
    _description = "Training Learning Activity Template"
    _order = "sequence, id"

    course_id = fields.Many2one("training.course", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="course_id.company_id", store=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True, translate=True)
    instructions = fields.Text(translate=True)
    criterion = fields.Selection(TEMPLATE_CRITERIA, required=True, default="declaration")
    optional = fields.Boolean()
    due_days = fields.Integer(
        string="Due After Access Opens (Days)", help="Zero uses the delivery deadline, if configured."
    )
    dependency_ids = fields.Many2many(
        "training.course.activity",
        "training_course_activity_dependency_rel",
        "activity_id",
        "dependency_id",
        string="Prerequisite Activities",
        domain="[('course_id', '=', course_id), ('id', '!=', id)]",
    )

    @api.constrains("dependency_ids", "optional", "due_days", "course_id")
    def _check_template(self):
        for activity in self:
            if activity.due_days < 0:
                raise ValidationError(self.env._("Use non-negative deadlines."))
            if any(d.course_id != activity.course_id for d in activity.dependency_ids):
                raise ValidationError(self.env._("Prerequisite activities must belong to the same training."))
            if not activity.optional and any(activity.dependency_ids.mapped("optional")):
                raise ValidationError(self.env._("An optional activity cannot block a required activity."))
            todo, seen = activity.dependency_ids, self.browse()
            while todo:
                if activity in todo:
                    raise ValidationError(self.env._("Activity dependencies cannot form a cycle."))
                seen |= todo
                todo = todo.dependency_ids - seen

    @api.model_create_multi
    def create(self, vals_list):
        self._require_coordinator()
        return super().create(vals_list)

    def write(self, vals):
        self._require_coordinator()
        return super().write(vals)

    def unlink(self):
        self._require_coordinator()
        return super().unlink()

    def _require_coordinator(self):
        if not self.env.su and not self.env.user.has_group(COORDINATOR):
            raise ValidationError(self.env._("Only the training coordinator may manage activity templates."))


class TrainingCourse(models.Model):
    _inherit = "training.course"  # pylint: disable=consider-merging-classes-inherited  # activity templates kept with their model

    learning_activity_template_ids = fields.One2many(
        "training.course.activity", "course_id", string="Learning Activity Templates", groups=COORDINATOR
    )


class TrainingDelivery(models.Model):
    _inherit = "training.delivery"  # pylint: disable=consider-merging-classes-inherited  # templates copied once at creation

    @api.model_create_multi
    def create(self, vals_list):
        deliveries = super().create(vals_list)
        deliveries.filtered(lambda d: d.kind == "session")._copy_activity_templates()
        return deliveries

    def _copy_activity_templates(self):
        """Copy the training's activity templates into each new delivery, keeping their prerequisites.

        Runs once, at creation: later template changes do not alter existing deliveries. The
        copy is made as the system because a delivery can be created from a confirmed sale.
        """
        for delivery in self:
            templates = delivery.program_id.course_id.sudo().learning_activity_template_ids
            if not templates:
                continue
            Activity = self.env["training.learning.activity"].sudo()
            copies = {}
            for template in templates.sorted(lambda t: (t.sequence, t.id)):
                copies[template.id] = Activity.create(
                    {
                        "delivery_id": delivery.id,
                        "sequence": template.sequence,
                        "name": template.name,
                        "instructions": template.instructions,
                        "criterion": template.criterion,
                        "optional": template.optional,
                        "due_days": template.due_days,
                    }
                )
                for lang, _name in self.env["res.lang"].get_installed():
                    translated = template.with_context(lang=lang)
                    copies[template.id].with_context(lang=lang).write(
                        {"name": translated.name, "instructions": translated.instructions}
                    )
            for template in templates.filtered("dependency_ids"):
                copies[template.id].dependency_ids = [(6, 0, [copies[d.id].id for d in template.dependency_ids])]
