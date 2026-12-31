ALTER TABLE cases
    ADD COLUMN is_demo boolean NOT NULL DEFAULT false;

COMMENT ON COLUMN cases.is_demo IS
    'Explicit data-governance flag. Only demo migrations may set it true.';

CREATE TABLE ai_summaries (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    version integer NOT NULL CHECK (version >= 1),
    status varchar(16) NOT NULL CHECK (status IN (
        'PENDING', 'PROCESSING', 'COMPLETED', 'ERROR'
    )),
    provider varchar(32) NOT NULL CHECK (btrim(provider) <> ''),
    requested_model varchar(128) NOT NULL CHECK (btrim(requested_model) <> ''),
    served_model varchar(128),
    requested_by uuid NOT NULL REFERENCES users(id),
    requested_at timestamptz NOT NULL DEFAULT now(),
    processing_started_at timestamptz,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts integer NOT NULL DEFAULT 3 CHECK (max_attempts >= 1),
    processing_token uuid,
    input_fingerprint varchar(64) NOT NULL
        CHECK (input_fingerprint ~ '^[0-9a-f]{64}$'),
    sections_config_version varchar(64),
    content jsonb,
    citations jsonb,
    input_tokens integer CHECK (input_tokens IS NULL OR input_tokens >= 0),
    output_tokens integer CHECK (output_tokens IS NULL OR output_tokens >= 0),
    error_code varchar(64),
    error_message text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_ai_summaries_case_version UNIQUE (case_id, version),
    CONSTRAINT ck_ai_summaries_processing CHECK (
        status <> 'PROCESSING'
        OR (processing_started_at IS NOT NULL AND processing_token IS NOT NULL)
    ),
    CONSTRAINT ck_ai_summaries_completed CHECK (
        status <> 'COMPLETED'
        OR (completed_at IS NOT NULL AND content IS NOT NULL AND citations IS NOT NULL
            AND served_model IS NOT NULL AND sections_config_version IS NOT NULL)
    ),
    CONSTRAINT ck_ai_summaries_error CHECK (
        status <> 'ERROR' OR (error_code IS NOT NULL AND error_message IS NOT NULL)
    )
);

CREATE UNIQUE INDEX uq_ai_summaries_active_case
    ON ai_summaries (case_id)
    WHERE status IN ('PENDING', 'PROCESSING');
CREATE INDEX idx_ai_summaries_queue
    ON ai_summaries (status, next_attempt_at, requested_at)
    WHERE status IN ('PENDING', 'PROCESSING');
CREATE INDEX idx_ai_summaries_case_history
    ON ai_summaries (case_id, version DESC);
CREATE INDEX idx_ai_summaries_requested_by
    ON ai_summaries (requested_by, requested_at DESC);

COMMENT ON TABLE ai_summaries IS
    'Versioned asynchronous AI summaries. Prompt/input text is deliberately not persisted.';
COMMENT ON COLUMN ai_summaries.input_fingerprint IS
    'SHA-256 of ai_case_input_payload(case_id)::text used for the completed generation.';
COMMENT ON COLUMN ai_summaries.citations IS
    'Structured citations with server-side verification state; invalid citations are retained.';

CREATE FUNCTION ai_case_input_payload(target_case_id uuid)
RETURNS jsonb
LANGUAGE sql
STABLE
AS $$
    SELECT jsonb_build_object(
        'case', jsonb_build_object(
            'id', c.id,
            'reference', c.reference,
            'title', c.title,
            'matter', c.case_type,
            'status', c.status,
            'description', c.description,
            'outcomeAssessment', c.outcome_assessment,
            'terminationType', c.termination_type,
            'outcomeReason', c.outcome_reason,
            'closedAt', c.closed_at
        ),
        'client', jsonb_build_object(
            'id', cl.id,
            'reference', cl.reference,
            'firstName', cl.first_name,
            'lastName', cl.last_name
        ),
        'documents', COALESCE((
            SELECT jsonb_agg(jsonb_build_object(
                'id', d.id,
                'filename', d.original_filename,
                'source', d.source,
                'status', d.status,
                'sha256', d.sha256,
                'createdAt', d.created_at,
                'processedAt', d.processed_at,
                'pages', COALESCE((
                    SELECT jsonb_agg(jsonb_build_object(
                        'id', p.id,
                        'pageNumber', p.page_number,
                        'requiresOcr', p.requires_ocr,
                        'ocrStatus', p.ocr_status,
                        'blocks', COALESCE((
                            SELECT jsonb_agg(jsonb_build_object(
                                'id', b.id,
                                'blockIndex', b.block_index,
                                'text', b.text,
                                'extractionMethod', b.extraction_method,
                                'confidence', b.confidence
                            ) ORDER BY b.extraction_method, b.block_index, b.id)
                            FROM document_text_blocks b
                            WHERE b.page_id = p.id
                        ), '[]'::jsonb)
                    ) ORDER BY p.page_number, p.id)
                    FROM document_pages p
                    WHERE p.document_id = d.id
                ), '[]'::jsonb)
            ) ORDER BY d.created_at, d.id)
            FROM documents d
            WHERE d.case_id = c.id
        ), '[]'::jsonb),
        'stages', COALESCE((
            SELECT jsonb_agg(to_jsonb(s) - 'case_id' - 'created_at' - 'updated_at'
                ORDER BY s.created_at, s.id)
            FROM case_stages s WHERE s.case_id = c.id
        ), '[]'::jsonb),
        'actions', COALESCE((
            SELECT jsonb_agg(to_jsonb(a) - 'case_id' - 'created_at' - 'updated_at'
                ORDER BY a.created_at, a.id)
            FROM case_actions a WHERE a.case_id = c.id
        ), '[]'::jsonb),
        'deadlines', COALESCE((
            SELECT jsonb_agg(to_jsonb(dl) - 'case_id' - 'created_at' - 'updated_at'
                ORDER BY dl.due_at, dl.id)
            FROM case_deadlines dl WHERE dl.case_id = c.id
        ), '[]'::jsonb),
        'waits', COALESCE((
            SELECT jsonb_agg(to_jsonb(w) - 'case_id' - 'created_at' - 'updated_at'
                ORDER BY w.started_at, w.id)
            FROM case_waits w WHERE w.case_id = c.id
        ), '[]'::jsonb),
        'communications', COALESCE((
            SELECT jsonb_agg(to_jsonb(cm) - 'case_id' - 'created_at' - 'updated_at'
                ORDER BY cm.occurred_at, cm.id)
            FROM communications cm WHERE cm.case_id = c.id
        ), '[]'::jsonb),
        'responses', COALESCE((
            SELECT jsonb_agg(jsonb_build_object(
                'id', rr.id,
                'respondedAt', rr.responded_at,
                'channel', rr.channel,
                'note', rr.note,
                'undoneAt', rr.undone_at,
                'communicationIds', COALESCE((
                    SELECT jsonb_agg(rrc.communication_id ORDER BY rrc.communication_id)
                    FROM response_registration_communications rrc
                    WHERE rrc.response_registration_id = rr.id
                ), '[]'::jsonb)
            ) ORDER BY rr.responded_at, rr.id)
            FROM response_registrations rr WHERE rr.case_id = c.id
        ), '[]'::jsonb)
    )
    FROM cases c
    JOIN clients cl ON cl.id = c.client_id
    WHERE c.id = target_case_id;
$$;

COMMENT ON FUNCTION ai_case_input_payload(uuid) IS
    'Canonical semantic input shared by API and worker for summary freshness checks.';
