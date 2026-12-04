"""The attendance collection mode moves from each session to the training: a
training takes the mode its sessions share, or « mixed » when they differ."""

from odoo.tools.sql import column_exists, table_exists


def migrate(cr, version):
    # Upgrades from older generations may not have the tables yet: the ORM creates them.
    if not table_exists(cr, "training_delivery") or not table_exists(cr, "training_session"):
        return
    if not column_exists(cr, "training_session", "attendance_mode"):
        return
    cr.execute("ALTER TABLE training_delivery ADD COLUMN IF NOT EXISTS attendance_mode varchar")
    cr.execute(
        """
        UPDATE training_delivery d
           SET attendance_mode = CASE WHEN s.modes = 1 THEN s.mode ELSE 'mixed' END
          FROM (SELECT delivery_id, COUNT(DISTINCT attendance_mode) AS modes, MIN(attendance_mode) AS mode
                  FROM training_session
                 WHERE attendance_mode IS NOT NULL
                 GROUP BY delivery_id) s
         WHERE s.delivery_id = d.id
        """
    )
    cr.execute("UPDATE training_delivery SET attendance_mode = 'electronic' WHERE attendance_mode IS NULL")
    # Sessions now follow their training.
    cr.execute(
        """
        UPDATE training_session s
           SET attendance_mode = d.attendance_mode
          FROM training_delivery d
         WHERE s.delivery_id = d.id AND s.attendance_mode IS DISTINCT FROM d.attendance_mode
        """
    )
    # The session form wizard no longer carries the mode: drop it from the stored
    # inherited view before the base view is validated during the update.
    cr.execute(
        r"""
        UPDATE ir_ui_view v
           SET arch_db = replace(v.arch_db::text, '<field name=\"attendance_mode\"/>', '')::jsonb
          FROM ir_model_data d
         WHERE d.model = 'ir.ui.view' AND d.res_id = v.id
           AND d.module = 'training_management' AND d.name = 'view_session_edit_attendance'
        """
    )
