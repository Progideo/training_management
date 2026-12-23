"""Undo only the default introduced in this upgrade transaction."""


def migrate(cr, version):
    cr.execute("""
        DO $d03$
        BEGIN
            IF current_setting('training_lti.d03_bridge', true) = 'on' THEN
                ALTER TABLE ir_ui_view ALTER COLUMN visibility DROP DEFAULT;
                PERFORM set_config('training_lti.d03_bridge', 'off', true);
            END IF;
        END;
        $d03$;
    """)
