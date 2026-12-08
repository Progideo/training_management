"""UX review of 8 December 2026: renamed menus and labels (« Sessions », sections by
phase). An update does not apply a changed French translation, so reload the French
terms of the records concerned."""

from odoo import SUPERUSER_ID, api
from odoo.tools import file_path
from odoo.tools.translate import TranslationImporter

MODULE = "training_management_interactive"
RECORDS = (
    "field_training_elearning_apply__delivery_ids",
    "field_training_elearning_usage__delivery_id",
    "resource_action",
    "resource_menu",
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    importer = TranslationImporter(cr, verbose=False)
    xmlids = ["%s.%s" % (MODULE, name) for name in RECORDS]
    for code, _name in env["res.lang"].get_installed():
        if code.split("_")[0] == "fr":
            importer.load_file(file_path("%s/i18n/fr.po" % MODULE), code, xmlids=xmlids)
    importer.save(overwrite=True, force_overwrite=True)
