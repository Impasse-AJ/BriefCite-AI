CREATE FUNCTION normalize_legacy_demo_case_status()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.id = '7bb9fc0b-5cbf-4da7-a638-789c24239302'::uuid
            AND NEW.reference = 'BC-DEMO-001' AND NEW.status = 'OPEN' THEN
        NEW.status := 'ACTIVE';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_cases_normalize_legacy_demo_status
    BEFORE INSERT OR UPDATE OF status ON cases
    FOR EACH ROW EXECUTE FUNCTION normalize_legacy_demo_case_status();

UPDATE cases SET status = 'ACTIVE' WHERE status = 'OPEN';

ALTER TABLE cases
    ADD COLUMN outcome_assessment varchar(32),
    ADD COLUMN termination_type varchar(32),
    ADD COLUMN outcome_reason text,
    ADD COLUMN termination_other_explanation text,
    ADD COLUMN closed_at timestamptz,
    ADD COLUMN closed_by uuid REFERENCES users(id),
    ADD CONSTRAINT ck_cases_matter CHECK (case_type IN (
        'BANK_FRAUD', 'ONLINE_FRAUD', 'CRYPTO_FRAUD', 'BROKER_TRADING',
        'DATA_BREACH', 'CYBERCRIME_CRIMINAL', 'CONTENT_REMOVAL',
        'SMART_CONTRACT', 'NATIONAL_LITIGATION', 'INTERNATIONAL_LITIGATION'
    )),
    ADD CONSTRAINT ck_cases_status CHECK (status IN ('ACTIVE', 'CLOSED')),
    ADD CONSTRAINT ck_cases_outcome_assessment CHECK (
        outcome_assessment IS NULL OR outcome_assessment IN (
            'FAVORABLE', 'PARTIALLY_FAVORABLE', 'UNFAVORABLE', 'NO_DECISION_ON_MERITS'
        )
    ),
    ADD CONSTRAINT ck_cases_termination_type CHECK (
        termination_type IS NULL OR termination_type IN (
            'RESOLUTION', 'SETTLEMENT', 'ENTITY_RECTIFICATION', 'WITHDRAWAL', 'OTHER'
        )
    ),
    ADD CONSTRAINT ck_cases_other_termination CHECK (
        termination_type <> 'OTHER'
        OR (termination_other_explanation IS NOT NULL
            AND btrim(termination_other_explanation) <> '')
    ),
    ADD CONSTRAINT ck_cases_closed_outcome CHECK (
        (status = 'ACTIVE'
            AND outcome_assessment IS NULL AND termination_type IS NULL
            AND outcome_reason IS NULL AND termination_other_explanation IS NULL
            AND closed_at IS NULL AND closed_by IS NULL)
        OR
        (status = 'CLOSED'
            AND outcome_assessment IS NOT NULL AND termination_type IS NOT NULL
            AND outcome_reason IS NOT NULL AND btrim(outcome_reason) <> ''
            AND closed_at IS NOT NULL AND closed_by IS NOT NULL)
    );

CREATE INDEX idx_cases_closed_by ON cases (closed_by) WHERE closed_by IS NOT NULL;

CREATE TABLE communications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    direction varchar(16) NOT NULL CHECK (direction IN ('INBOUND', 'OUTBOUND')),
    channel varchar(16) NOT NULL CHECK (channel IN (
        'EMAIL', 'PHONE', 'WHATSAPP', 'PORTAL', 'IN_PERSON', 'OTHER'
    )),
    counterparty_type varchar(24) NOT NULL CHECK (counterparty_type IN (
        'CLIENT', 'BANK', 'COURT', 'COUNTERPARTY', 'AUTHORITY',
        'PLATFORM', 'EXPERT', 'OTHER'
    )),
    occurred_at timestamptz NOT NULL,
    sender varchar(320),
    recipients text,
    subject varchar(998),
    summary text,
    provider_message_id varchar(998),
    in_reply_to_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_communications_case_provider UNIQUE (case_id, provider_message_id),
    CONSTRAINT uq_communications_id_case UNIQUE (id, case_id),
    CONSTRAINT fk_communications_reply_case FOREIGN KEY (in_reply_to_id, case_id)
        REFERENCES communications(id, case_id),
    CONSTRAINT ck_communications_email_sender CHECK (
        channel <> 'EMAIL' OR (sender IS NOT NULL AND btrim(sender) <> '')
    )
);
CREATE INDEX idx_communications_case_occurred
    ON communications (case_id, occurred_at, id);
CREATE INDEX idx_communications_in_reply_to ON communications (in_reply_to_id)
    WHERE in_reply_to_id IS NOT NULL;

INSERT INTO communications (
    case_id, direction, channel, counterparty_type, occurred_at,
    sender, subject, provider_message_id
)
SELECT d.case_id, 'INBOUND', 'EMAIL', 'CLIENT', min(d.email_received_at),
       min(d.email_sender), min(d.email_subject), d.email_message_id
FROM documents d
WHERE d.source = 'EMAIL' AND d.email_message_id IS NOT NULL
GROUP BY d.case_id, d.email_message_id
ON CONFLICT (case_id, provider_message_id) DO NOTHING;

ALTER TABLE documents
    ADD COLUMN communication_id uuid;

UPDATE documents d
SET communication_id = c.id
FROM communications c
WHERE d.case_id = c.case_id AND d.email_message_id = c.provider_message_id;

ALTER TABLE documents
    ADD CONSTRAINT uq_documents_id_case UNIQUE (id, case_id),
    ADD CONSTRAINT fk_documents_communication_case
        FOREIGN KEY (communication_id, case_id)
        REFERENCES communications(id, case_id);

CREATE INDEX idx_documents_communication_id ON documents (communication_id)
    WHERE communication_id IS NOT NULL;

CREATE TABLE case_stages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    stage_type varchar(40) NOT NULL CHECK (stage_type IN (
        'BANK_CUSTOMER_SERVICE', 'BANK_OF_SPAIN', 'BROKER_PLATFORM_CLAIM',
        'NEGOTIATION', 'CONTENT_PLATFORM', 'AEPD', 'CRIMINAL_PROCEEDINGS',
        'FIRST_INSTANCE', 'APPEAL', 'CASSATION', 'ENFORCEMENT'
    )),
    route varchar(24) NOT NULL CHECK (route IN (
        'EXTRAJUDICIAL', 'ADMINISTRATIVE', 'PLATFORM', 'CIVIL',
        'CRIMINAL', 'ENFORCEMENT'
    )),
    step varchar(64) NOT NULL CHECK (btrim(step) <> ''),
    authority varchar(255) NOT NULL CHECK (btrim(authority) <> ''),
    status varchar(16) NOT NULL CHECK (status IN (
        'PLANNED', 'IN_PROGRESS', 'SUSPENDED', 'COMPLETED', 'CANCELLED'
    )),
    started_at timestamptz,
    ended_at timestamptz,
    review_at timestamptz,
    result text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_case_stages_suspended_review CHECK (
        status <> 'SUSPENDED' OR review_at IS NOT NULL
    ),
    CONSTRAINT ck_case_stages_dates CHECK (
        (status = 'PLANNED'
            AND started_at IS NULL AND ended_at IS NULL AND review_at IS NULL)
        OR (status = 'IN_PROGRESS'
            AND started_at IS NOT NULL AND ended_at IS NULL AND review_at IS NULL)
        OR (status = 'SUSPENDED'
            AND started_at IS NOT NULL AND ended_at IS NULL AND review_at IS NOT NULL)
        OR (status = 'COMPLETED'
            AND started_at IS NOT NULL AND ended_at IS NOT NULL AND review_at IS NULL)
        OR (status = 'CANCELLED'
            AND ended_at IS NOT NULL AND review_at IS NULL)
    )
);
CREATE INDEX idx_case_stages_case_status ON case_stages (case_id, status, started_at);

CREATE TABLE case_actions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    title varchar(255) NOT NULL CHECK (btrim(title) <> ''),
    kind varchar(24) NOT NULL CHECK (kind IN (
        'FILING', 'CLIENT_CONTACT', 'EVIDENCE', 'HEARING', 'INTERNAL', 'OTHER'
    )),
    assignee_id uuid REFERENCES users(id),
    due_at timestamptz,
    status varchar(16) NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'COMPLETED', 'CANCELLED')),
    completed_at timestamptz,
    source_document_id uuid,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_case_actions_id_case UNIQUE (id, case_id),
    CONSTRAINT fk_case_actions_source_document FOREIGN KEY (source_document_id, case_id)
        REFERENCES documents(id, case_id),
    CONSTRAINT ck_case_actions_completed_at CHECK (
        (status = 'OPEN' AND completed_at IS NULL)
        OR (status IN ('COMPLETED', 'CANCELLED') AND completed_at IS NOT NULL)
    )
);
CREATE INDEX idx_case_actions_case_status_due ON case_actions (case_id, status, due_at);
CREATE INDEX idx_case_actions_assignee ON case_actions (assignee_id)
    WHERE assignee_id IS NOT NULL;
CREATE INDEX idx_case_actions_source_document ON case_actions (source_document_id)
    WHERE source_document_id IS NOT NULL;

CREATE TABLE case_deadlines (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    title varchar(255) NOT NULL CHECK (btrim(title) <> ''),
    deadline_type varchar(24) NOT NULL CHECK (deadline_type IN (
        'PRECLUSIVE', 'LIMITATION', 'OTHER_LEGAL'
    )),
    due_at timestamptz NOT NULL,
    source text NOT NULL CHECK (btrim(source) <> ''),
    calculation_explanation text NOT NULL CHECK (btrim(calculation_explanation) <> ''),
    status varchar(16) NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'COMPLETED', 'CANCELLED')),
    verified_by uuid REFERENCES users(id),
    verified_at timestamptz,
    completed_at timestamptz,
    source_document_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT fk_case_deadlines_source_document FOREIGN KEY (source_document_id, case_id)
        REFERENCES documents(id, case_id),
    CONSTRAINT ck_case_deadlines_verification CHECK (
        (verified_by IS NULL AND verified_at IS NULL)
        OR (verified_by IS NOT NULL AND verified_at IS NOT NULL)
    ),
    CONSTRAINT ck_case_deadlines_completed_at CHECK (
        (status = 'OPEN' AND completed_at IS NULL)
        OR (status IN ('COMPLETED', 'CANCELLED') AND completed_at IS NOT NULL)
    )
);
CREATE INDEX idx_case_deadlines_case_status_due
    ON case_deadlines (case_id, status, due_at);
CREATE INDEX idx_case_deadlines_verified_by ON case_deadlines (verified_by)
    WHERE verified_by IS NOT NULL;
CREATE INDEX idx_case_deadlines_source_document ON case_deadlines (source_document_id)
    WHERE source_document_id IS NOT NULL;

CREATE TABLE case_waits (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    waiting_for varchar(24) NOT NULL CHECK (waiting_for IN (
        'CLIENT', 'BANK', 'COURT', 'COUNTERPARTY', 'AUTHORITY',
        'PLATFORM', 'EXPERT', 'OTHER'
    )),
    description varchar(255) NOT NULL CHECK (btrim(description) <> ''),
    started_at timestamptz NOT NULL,
    expected_at timestamptz,
    status varchar(16) NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'RECEIVED', 'CANCELLED')),
    closed_at timestamptz,
    source_action_id uuid,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT fk_case_waits_source_action FOREIGN KEY (source_action_id, case_id)
        REFERENCES case_actions(id, case_id),
    CONSTRAINT ck_case_waits_closed_at CHECK (
        (status = 'OPEN' AND closed_at IS NULL)
        OR (status IN ('RECEIVED', 'CANCELLED') AND closed_at IS NOT NULL)
    )
);
CREATE INDEX idx_case_waits_case_status_expected ON case_waits (case_id, status, expected_at);
CREATE INDEX idx_case_waits_source_action ON case_waits (source_action_id)
    WHERE source_action_id IS NOT NULL;

CREATE TABLE response_registrations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    registered_by uuid NOT NULL REFERENCES users(id),
    responded_at timestamptz NOT NULL,
    channel varchar(16) NOT NULL CHECK (channel IN (
        'EMAIL', 'PHONE', 'WHATSAPP', 'PORTAL', 'IN_PERSON', 'OTHER'
    )),
    note text,
    undone_at timestamptz,
    undone_by uuid REFERENCES users(id),
    undo_note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_response_registrations_id_case UNIQUE (id, case_id),
    CONSTRAINT ck_response_registrations_undo CHECK (
        (undone_at IS NULL AND undone_by IS NULL AND undo_note IS NULL)
        OR (undone_at IS NOT NULL AND undone_by IS NOT NULL)
    )
);
CREATE INDEX idx_response_registrations_case ON response_registrations (case_id, responded_at);
CREATE INDEX idx_response_registrations_registered_by ON response_registrations (registered_by);
CREATE INDEX idx_response_registrations_undone_by ON response_registrations (undone_by)
    WHERE undone_by IS NOT NULL;

CREATE TABLE response_registration_communications (
    response_registration_id uuid NOT NULL,
    communication_id uuid NOT NULL,
    case_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (response_registration_id, communication_id),
    FOREIGN KEY (response_registration_id, case_id)
        REFERENCES response_registrations(id, case_id) ON DELETE CASCADE,
    FOREIGN KEY (communication_id, case_id)
        REFERENCES communications(id, case_id) ON DELETE CASCADE
);
CREATE INDEX idx_response_communications_communication
    ON response_registration_communications (communication_id);
CREATE INDEX idx_response_communications_case ON response_registration_communications (case_id);

INSERT INTO case_access (case_id, user_id)
SELECT c.id, u.id
FROM cases c CROSS JOIN users u
WHERE u.enabled AND u.role = 'LAWYER'
ON CONFLICT DO NOTHING;

CREATE FUNCTION grant_case_access_to_enabled_lawyers()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO case_access (case_id, user_id)
    SELECT NEW.id, u.id FROM users u
    WHERE u.enabled AND u.role = 'LAWYER'
    ON CONFLICT DO NOTHING;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_cases_grant_access
    AFTER INSERT ON cases
    FOR EACH ROW EXECUTE FUNCTION grant_case_access_to_enabled_lawyers();

COMMENT ON COLUMN cases.case_type IS
    'Primary legal matter. Values are constrained by ck_cases_matter.';
COMMENT ON TABLE communications IS
    'Inbound and outbound chronology. One provider message may own multiple documents.';
COMMENT ON TABLE response_registrations IS
    'Manual organization marker; it is not an outbound communication or an objective response metric.';
COMMENT ON COLUMN case_deadlines.calculation_explanation IS
    'Manual explanation of the legal deadline calculation; no automatic calculation is performed.';
