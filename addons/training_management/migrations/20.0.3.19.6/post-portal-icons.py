"""Refresh only the original noupdate artwork. Keep custom and hidden cards and the previous files."""

from hashlib import sha256

from odoo import SUPERUSER_ID, api
from odoo.tools import BinaryBytes, file_open

ICONS = (
    (
        "training_management.portal_entry_courses",
        "training_management/static/src/img/portal-courses.svg",
        "9cec56d5cbf9e6b3e9ac457eace0b52b85dc36a4ab6f94b8b8d2a322d985c65c",
    ),
    (
        "training_management.portal_entry_date_alerts",
        "training_management/static/src/img/portal-date-alerts.svg",
        "e43caee56e1faaac323024929ddbedb11380cef1f49cea5adbd15b1279d5c4b8",
    ),
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    for xmlid, path, original in ICONS:
        entry = env.ref(xmlid, raise_if_not_found=False)
        if not entry or not entry.image or sha256(entry.image.content).hexdigest() != original:
            continue
        # Upgrades keep every stored file referenced: retire the previous artwork as a
        # detached attachment of the card instead of overwriting its file.
        previous = env["ir.attachment"].search(
            [("res_model", "=", entry._name), ("res_id", "=", entry.id), ("res_field", "=", "image")]
        )
        previous.write({"res_field": False})
        entry.invalidate_recordset(["image"])
        with file_open(path, "rb") as stream:
            entry.write({"image": BinaryBytes(stream.read())})
