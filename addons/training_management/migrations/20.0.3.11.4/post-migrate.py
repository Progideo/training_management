"""« Mes formations »: a changed French translation is not applied by an update, so reload
the French terms of the records showing « My courses » / « My training »."""

from odoo import SUPERUSER_ID, api
from odoo.tools import file_path
from odoo.tools.translate import TranslationImporter

MODULE = "training_management"
RECORDS = (
    "portal_entry_courses",
    "portal_participant_home",
    "portal_path_home",
    "portal_paths_from_trainings",
    "portal_training",
    "portal_training_finished",
    "portal_training_navigation",
    "portal_training_path",
    "portal_training_paths",
    "portal_trainings",
    "practice_portal",
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    importer = TranslationImporter(cr, verbose=False)
    xmlids = ["%s.%s" % (MODULE, name) for name in RECORDS]
    for code, _name in env["res.lang"].get_installed():
        if code.split("_")[0] == "fr":
            importer.load_file(file_path("%s/i18n/fr.po" % MODULE), code, xmlids=xmlids)
    importer.save(overwrite=True, force_overwrite=True)
