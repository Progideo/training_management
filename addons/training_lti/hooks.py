"""Transfer ownership before Odoo reflects the new core and loads its XML."""

from pathlib import Path


def pre_init_hook(env):
    env.flush_all()
    env.cr.execute(Path(__file__).with_name("adopt.sql").read_text(encoding="utf-8"))
    env.invalidate_all(flush=False)
    env.transaction.invalidate_ormcache()
