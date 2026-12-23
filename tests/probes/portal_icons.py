"""Check installed portal images and a hidden card across two upgrades."""
# ruff: noqa: F821 -- env is provided by the disposable Odoo shell.

import os
from hashlib import sha256

from odoo.tools import file_open

if env.cr.dbname != "tm_s01_test_portal_icons":
    raise RuntimeError("Disposable portal icons database only")
phase = os.environ["PORTAL_ICONS_PHASE"]
if phase not in ("before", "after", "preserved"):
    raise RuntimeError(f"Unknown portal icons phase: {phase}")
cards = (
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
for xmlid, path, old in cards:
    card = env.ref(xmlid)
    with file_open(path, "rb") as stream:
        expected = stream.read()
    assert card.image.content == expected
    assert (sha256(expected).hexdigest() == old) == (phase == "before")
    if phase == "before":
        card.write({"show_in_portal": False, "sequence": 327})
    else:
        assert not card.show_in_portal and card.sequence == 327
env.cr.commit()
print("PORTAL_ICONS_OK", phase)
