"""Recette of 12 December 2026: reload two `noupdate` email templates once from the module data,
with their French translation — the tutoring subject now says confirmed or cancelled (#73), and the
date alert gives the session date and timezone (#78)."""

from odoo import SUPERUSER_ID, api
from odoo.tools import convert_file, file_path
from odoo.tools.translate import TranslationImporter

MODULE = "training_management"
TEMPLATES = ("mail_template_tutoring_notice", "mail_template_date_alert_notice")


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    data = env["ir.model.data"].sudo()
    for name in TEMPLATES:
        # Only these two records: other templates may have been edited on purpose.
        data.search([("module", "=", MODULE), ("name", "=", name)]).noupdate = False
    convert_file(env, MODULE, "data/training_mail_templates.xml", {}, mode="update", noupdate=True)
    importer = TranslationImporter(cr, verbose=False)
    xmlids = ["%s.%s" % (MODULE, name) for name in TEMPLATES]
    for code, _name in env["res.lang"].get_installed():
        if code.split("_")[0] == "fr":
            importer.load_file(file_path("%s/i18n/fr.po" % MODULE), code, xmlids=xmlids)
    importer.save(overwrite=True, force_overwrite=True)
