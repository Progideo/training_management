"""UX review of 8 December 2026: renamed menus and labels (« Sessions », sections by
phase). An update does not apply a changed French translation, so reload the French
terms of the records concerned."""

from odoo import SUPERUSER_ID, api
from odoo.tools import file_path
from odoo.tools.translate import TranslationImporter

MODULE = "training_gamification"
RECORDS = (
    "action_delivery_launch_challenge",
    "field_gamification_challenge__training_delivery_id",
    "field_gamification_challenge__training_template",
    "field_training_gamification_challenge_launch__delivery_id",
    "field_training_gamification_point__delivery_id",
    "model_training_delivery",
    "view_challenge_launch_form",
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    importer = TranslationImporter(cr, verbose=False)
    xmlids = ["%s.%s" % (MODULE, name) for name in RECORDS]
    for code, _name in env["res.lang"].get_installed():
        if code.split("_")[0] == "fr":
            importer.load_file(file_path("%s/i18n/fr.po" % MODULE), code, xmlids=xmlids)
    importer.save(overwrite=True, force_overwrite=True)
