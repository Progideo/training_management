-- D02. One transaction, no key material, no rewriting of business records.
DO $adopt$
DECLARE
    old_id integer;
    new_id integer;
    old_state text;
    old_version text;
    expected text[] := ARRAY[
        'privilege_lti','group_lti_support','group_lti_admin',
        'issuer_admin','issuer_support','issuer_company','tool_admin','tool_support','tool_company',
        'deployment_admin','deployment_support','deployment_company','event_support','event_company',
        'issuer_list','issuer_form','tool_list','tool_form','deployment_list','deployment_form',
        'event_list','menu_root','menu_issuer','menu_tool','menu_deployment','menu_event',
        'action_issuer','action_tool','action_deployment','action_event',
        'model_training_lti_issuer','model_training_lti_tool','model_training_lti_deployment',
        'model_training_lti_replay','model_training_lti_subject','model_training_lti_event',
        'field_training_lti_replay__membership_ref','field_training_lti_replay__slide_ref'
    ];
    names text[] := ARRAY['training.lti.issuer','training.lti.tool','training.lti.deployment',
                           'training.lti.subject','training.lti.replay','training.lti.event'];
BEGIN
    SELECT id,state,latest_version INTO old_id,old_state,old_version
      FROM ir_module_module WHERE name='training_elearning_lti' FOR UPDATE;
    IF to_regclass('training_lti_replay') IS NULL THEN
        IF old_state IN ('installed','to upgrade','to remove')
           OR to_regclass('training_lti_issuer') IS NOT NULL
           OR EXISTS (SELECT 1 FROM ir_model_data WHERE module='training_elearning_lti' AND name=ANY(expected))
        THEN RAISE EXCEPTION 'D02_INCOMPLETE_SOURCE'; END IF;
        RETURN;
    END IF;
    IF old_state IS DISTINCT FROM 'to upgrade' OR old_version IS NULL
       OR old_version NOT IN ('20.0.1.1.0','20.0.1.1.1')
    THEN RAISE EXCEPTION 'D02_UNSUPPORTED_SOURCE'; END IF;
    SELECT id INTO STRICT new_id FROM ir_module_module WHERE name='training_lti' FOR UPDATE;
    IF EXISTS (SELECT 1 FROM ir_model_data WHERE module='training_lti')
    THEN RAISE EXCEPTION 'D02_TARGET_CONFLICT'; END IF;
    IF (SELECT count(*) FROM ir_model_data WHERE module='training_elearning_lti'
        AND name=ANY(expected) AND res_id IS NOT NULL) <> cardinality(expected)
       OR (SELECT count(*) FROM ir_model WHERE model=ANY(names)) <> 6
    THEN RAISE EXCEPTION 'D02_MISSING_IDENTIFIERS'; END IF;
    LOCK TABLE training_lti_replay IN ACCESS EXCLUSIVE MODE;
    -- Discard only pre-split browser tickets. Nonce fingerprints have no locator.
    DELETE FROM training_lti_replay WHERE locator IS NOT NULL;
    ALTER TABLE training_lti_replay RENAME COLUMN membership_ref TO grant_ref;
    ALTER TABLE training_lti_replay RENAME COLUMN slide_ref TO resource_ref;
    UPDATE ir_model_fields SET name=CASE name WHEN 'membership_ref' THEN 'grant_ref' ELSE 'resource_ref' END
     WHERE model='training.lti.replay' AND name IN ('membership_ref','slide_ref');
    IF (SELECT count(*) FROM ir_model_fields WHERE model='training.lti.replay'
        AND name IN ('grant_ref','resource_ref')) <> 2 THEN RAISE EXCEPTION 'D02_REPLAY_METADATA'; END IF;

    UPDATE ir_model_constraint SET module=new_id WHERE module=old_id
        AND model IN (SELECT id FROM ir_model WHERE model=ANY(names));
    UPDATE ir_model_data AS d SET module='training_lti',
        name=CASE d.name WHEN 'field_training_lti_replay__membership_ref' THEN 'field_training_lti_replay__grant_ref'
                         WHEN 'field_training_lti_replay__slide_ref' THEN 'field_training_lti_replay__resource_ref'
                         ELSE d.name END
    WHERE d.module='training_elearning_lti' AND (
        d.name=ANY(expected)
        OR (d.model='ir.model.fields' AND d.res_id IN (SELECT id FROM ir_model_fields WHERE model=ANY(names)))
        OR (d.model='ir.model.fields.selection' AND d.res_id IN
            (SELECT s.id FROM ir_model_fields_selection s JOIN ir_model_fields f ON f.id=s.field_id WHERE f.model=ANY(names)))
        OR (d.model='ir.model.constraint' AND d.res_id IN
            (SELECT id FROM ir_model_constraint WHERE module=new_id))
    );
END;
$adopt$;
