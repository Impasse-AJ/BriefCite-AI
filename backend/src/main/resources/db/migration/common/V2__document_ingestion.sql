ALTER TABLE documents
    ADD COLUMN email_sender varchar(320),
    ADD COLUMN email_subject varchar(998),
    ADD COLUMN email_message_id varchar(998),
    ADD COLUMN email_received_at timestamptz,
    ADD CONSTRAINT ck_documents_source
        CHECK (source IN ('EMAIL', 'PORTAL', 'MANUAL', 'API')),
    ADD CONSTRAINT ck_documents_status
        CHECK (status IN ('RECEIVED', 'PROCESSING', 'PROCESSED', 'ERROR')),
    ADD CONSTRAINT ck_documents_email_metadata
        CHECK (
            (source = 'EMAIL' AND email_sender IS NOT NULL
                AND email_message_id IS NOT NULL AND email_received_at IS NOT NULL)
            OR
            (source <> 'EMAIL' AND email_sender IS NULL AND email_subject IS NULL
                AND email_message_id IS NULL AND email_received_at IS NULL)
        );

CREATE TABLE case_access (
    case_id uuid NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (case_id, user_id)
);
CREATE INDEX idx_case_access_user_id ON case_access (user_id);
