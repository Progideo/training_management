"""Bridge the website column only while Odoo loads the new backend views."""


def migrate(cr, version):
    cr.execute("""
        DO $d03$
        BEGIN
            PERFORM set_config('training_lti.d03_bridge', 'off', true);
            IF EXISTS (
                SELECT FROM pg_attribute WHERE attrelid='ir_ui_view'::regclass
                    AND attname='visibility' AND NOT attisdropped AND attnotnull AND NOT atthasdef
            ) THEN
                LOCK TABLE ir_ui_view IN ACCESS EXCLUSIVE MODE NOWAIT;
                IF EXISTS (
                    SELECT FROM pg_attribute WHERE attrelid='ir_ui_view'::regclass
                        AND attname='visibility' AND NOT attisdropped AND attnotnull AND NOT atthasdef
                ) THEN
                    ALTER TABLE ir_ui_view ALTER COLUMN visibility SET DEFAULT 'public';
                    PERFORM set_config('training_lti.d03_bridge', 'on', true);
                END IF;
            END IF;
        END;
        $d03$;
    """)
