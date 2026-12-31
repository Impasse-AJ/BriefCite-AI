ALTER TABLE ai_summaries
    ADD COLUMN provider_stop_reason varchar(64),
    ADD COLUMN provider_request_id varchar(255),
    ADD CONSTRAINT ck_ai_summaries_error_without_content CHECK (
        status <> 'ERROR' OR (content IS NULL AND citations IS NULL)
    );

COMMENT ON COLUMN ai_summaries.provider_stop_reason IS
    'Provider completion reason retained even when the HTTP 200 response cannot form a summary.';
COMMENT ON COLUMN ai_summaries.provider_request_id IS
    'Technical provider request identifier. Does not contain prompt or response text.';
COMMENT ON CONSTRAINT ck_ai_summaries_error_without_content ON ai_summaries IS
    'Failed generations retain usage and technical metadata, never partial generated content.';
