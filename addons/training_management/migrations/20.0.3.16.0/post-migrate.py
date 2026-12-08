"""UX review of 8 December 2026: renamed menus and labels (« Sessions », sections by
phase). An update does not apply a changed French translation, so reload the French
terms of the records concerned.

Tutoring becomes an option of the Settings screen: existing databases keep it
enabled, as it was before the option existed."""

from odoo import SUPERUSER_ID, api
from odoo.tools import file_path
from odoo.tools.translate import TranslationImporter

MODULE = "training_management"
RECORDS = (
    "action_evaluation",
    "action_feedback",
    "action_feedback_campaign",
    "action_training_config_settings",
    "action_training_courses",
    "action_training_deliveries",
    "certificate_document",
    "certificate_verification",
    "company_training",
    "constraint_training_delivery_unique_reference",
    "constraint_training_enrollment_unique_open_participant",
    "constraint_training_intra_version_unique_version",
    "constraint_training_material_assignment_unique_reference",
    "constraint_training_seat_allocation_unique_source",
    "dashboard_participant",
    "field_res_config_settings__group_training_tutoring",
    "field_training_adaptation__delivery_id",
    "field_training_attendance_edit__delivery_id",
    "field_training_closure__delivery_id",
    "field_training_complaint__delivery_id",
    "field_training_dashboard_line__delivery_id",
    "field_training_delivery__evaluation_instructor_ids",
    "field_training_delivery__learning_tutor_id",
    "field_training_delivery_dates__delivery_id",
    "field_training_enrollment__delivery_id",
    "field_training_enrollment_operation__source_delivery_id",
    "field_training_evaluation_assignment__delivery_id",
    "field_training_evaluation_authorization__delivery_id",
    "field_training_feedback_campaign__delivery_id",
    "field_training_improvement__delivery_id",
    "field_training_improvement__implementation",
    "field_training_intra_version__delivery_id",
    "field_training_invitation__delivery_id",
    "field_training_invitation_send__delivery_id",
    "field_training_learning_activity__delivery_id",
    "field_training_learning_activity__due_days",
    "field_training_learning_notice__delivery_id",
    "field_training_material_assignment__delivery_id",
    "field_training_notification__delivery_id",
    "field_training_operation__delivery_id",
    "field_training_path_assignment__delivery_id",
    "field_training_practice_action__delivery_id",
    "field_training_practice_notice__delivery_id",
    "field_training_publication__delivery_id",
    "field_training_quality_record__delivery_id",
    "field_training_seat_allocation__delivery_id",
    "field_training_session__delivery_id",
    "field_training_session_alert_notice__delivery_id",
    "field_training_session_edit__delivery_id",
    "field_training_session_publication_inspection__delivery_id",
    "field_training_tutoring_booking__delivery_id",
    "field_training_tutoring_entitlement__delivery_id",
    "field_training_tutoring_notice__delivery_id",
    "field_training_tutoring_slot__delivery_id",
    "group_training_tutoring",
    "menu_evaluation",
    "menu_feedback",
    "menu_feedback_campaign",
    "menu_training_commercial",
    "menu_training_courses",
    "menu_training_dashboard",
    "menu_training_deliveries",
    "menu_training_organisation",
    "menu_training_path_assignments",
    "menu_training_pedagogy",
    "menu_training_sessions",
    "menu_training_settings",
    "menu_training_technical",
    "model_training_delivery",
    "model_training_delivery_dates",
    "model_training_material_assignment",
    "portal_dashboard",
    "portal_dashboard_deliveries",
    "portal_learning_content",
    "publication_form",
    "res_config_settings_view_form",
    "selection__training_enrollment_operation__operation__postpone",
    "view_dashboard_form",
    "view_dashboard_search",
    "view_enrollment_learning",
    "view_improvement_form",
    "view_learning_activity_form",
    "view_training_allocation_search",
    "view_training_closure_form",
    "view_training_course_form_activities",
    "view_training_course_form_programs",
    "view_training_delivery_form",
    "view_training_delivery_search",
    "view_training_enrollment_search",
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    coordinator = env.ref("training_management.group_training_coordinator")
    coordinator._apply_group(env.ref("training_management.group_training_tutoring"))
    importer = TranslationImporter(cr, verbose=False)
    xmlids = ["%s.%s" % (MODULE, name) for name in RECORDS]
    for code, _name in env["res.lang"].get_installed():
        if code.split("_")[0] == "fr":
            importer.load_file(file_path("%s/i18n/fr.po" % MODULE), code, xmlids=xmlids)
    importer.save(overwrite=True, force_overwrite=True)
