"""Request of 23 December 2026: the staff alert says what happened and links to the record. Its
`noupdate` template is reloaded once from the module data, with its French translation."""

from odoo import SUPERUSER_ID, api
from odoo.tools import convert_file, file_path
from odoo.tools.translate import TranslationImporter

MODULE = "training_management"
TEMPLATES = ("mail_template_operator_notice",)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    data = env["ir.model.data"].sudo()
    for name in TEMPLATES:
        # Only this record: other templates may have been edited on purpose.
        data.search([("module", "=", MODULE), ("name", "=", name)]).noupdate = False
    convert_file(env, MODULE, "data/training_mail_templates.xml", {}, mode="update", noupdate=True)
    importer = TranslationImporter(cr, verbose=False)
    xmlids = ["%s.%s" % (MODULE, name) for name in TEMPLATES]
    for code, _name in env["res.lang"].get_installed():
        if code.split("_")[0] == "fr":
            importer.load_file(file_path("%s/i18n/fr.po" % MODULE), code, xmlids=xmlids)
    importer.save(overwrite=True, force_overwrite=True)
