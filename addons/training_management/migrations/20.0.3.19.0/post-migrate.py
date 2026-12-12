"""Recette of 12 December 2026 (evening): the French date alert lacked the session date and timezone
(#78). Its translation is reloaded once, for this template only."""

from odoo import SUPERUSER_ID, api
from odoo.tools import file_path
from odoo.tools.translate import TranslationImporter

MODULE = "training_management"
XMLID = "%s.mail_template_date_alert_notice" % MODULE


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    importer = TranslationImporter(cr, verbose=False)
    for code, _name in env["res.lang"].get_installed():
        if code.split("_")[0] == "fr":
            importer.load_file(file_path("%s/i18n/fr.po" % MODULE), code, xmlids=[XMLID])
    importer.save(overwrite=True, force_overwrite=True)
