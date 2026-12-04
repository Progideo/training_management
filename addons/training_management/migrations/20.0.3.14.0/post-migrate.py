"""« My signature » card removed: a new signature is drawn at each signing."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    entry = env.ref("training_management.portal_entry_signature", raise_if_not_found=False)
    if entry:
        entry.unlink()
