"""Check installed portal images and a hidden card across two upgrades."""
# ruff: noqa: F821 -- env is provided by the disposable Odoo shell.

import os
from hashlib import sha1, sha256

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
previous = []
for xmlid, path, old in cards:
    card = env.ref(xmlid)
    with file_open(path, "rb") as stream:
        expected = stream.read()
    assert card.image.content == expected
    assert (sha256(expected).hexdigest() == old) == (phase == "before")
    current = env["ir.attachment"].search(
        [("res_model", "=", card._name), ("res_id", "=", card.id), ("res_field", "=", "image")]
    )
    assert len(current) == 1 and current.store_fname
    if phase == "before":
        card.write({"show_in_portal": False, "sequence": 327})
        previous.append(f"{card.id}:{current.store_fname}:{current.checksum}")
    else:
        assert not card.show_in_portal and card.sequence == 327
params = env["ir.config_parameter"]
if phase == "before":
    params.set_str("tm_ci.portal_icons.previous", ",".join(previous))
else:
    # The upgrade must keep each previous file stored and referenced, detached from its card.
    for item in params.get_str("tm_ci.portal_icons.previous").split(","):
        card_id, store_fname, checksum = item.split(":")
        kept = env["ir.attachment"].search(
            [
                ("res_model", "=", "portal.entry"),
                ("res_id", "=", int(card_id)),
                ("res_field", "=", False),
                ("store_fname", "=", store_fname),
            ]
        )
        assert len(kept) == 1 and kept.checksum == checksum and sha1(kept.raw).hexdigest() == checksum
env.cr.commit()
print("PORTAL_ICONS_OK", phase)
