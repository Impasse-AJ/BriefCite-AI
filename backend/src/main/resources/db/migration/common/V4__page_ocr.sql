ALTER TABLE document_text_blocks
    DROP CONSTRAINT uq_document_text_blocks_page_index,
    ADD CONSTRAINT uq_document_text_blocks_page_method_index
        UNIQUE (page_id, extraction_method, block_index);

ALTER TABLE document_pages
    ADD COLUMN ocr_status varchar(16) NOT NULL DEFAULT 'NOT_REQUIRED',
    ADD COLUMN ocr_started_at timestamptz,
    ADD COLUMN ocr_next_attempt_at timestamptz,
    ADD COLUMN ocr_processed_at timestamptz,
    ADD COLUMN ocr_attempts integer NOT NULL DEFAULT 0,
    ADD COLUMN ocr_error text,
    ADD COLUMN ocr_engine varchar(32),
    ADD COLUMN ocr_engine_version varchar(64),
    ADD COLUMN ocr_renderer varchar(32),
    ADD COLUMN ocr_renderer_version varchar(64),
    ADD COLUMN ocr_render_dpi integer,
    ADD COLUMN ocr_language varchar(32),
    ADD COLUMN ocr_confidence numeric(5,2),
    ADD CONSTRAINT ck_document_pages_ocr_status
        CHECK (ocr_status IN ('NOT_REQUIRED', 'PENDING', 'PROCESSING', 'PROCESSED', 'ERROR')),
    ADD CONSTRAINT ck_document_pages_ocr_attempts CHECK (ocr_attempts >= 0),
    ADD CONSTRAINT ck_document_pages_ocr_dpi
        CHECK (ocr_render_dpi IS NULL OR ocr_render_dpi BETWEEN 72 AND 300),
    ADD CONSTRAINT ck_document_pages_ocr_confidence
        CHECK (ocr_confidence IS NULL OR ocr_confidence BETWEEN 0 AND 100),
    ADD CONSTRAINT ck_document_pages_ocr_required
        CHECK (requires_ocr OR ocr_status = 'NOT_REQUIRED');

UPDATE document_pages
SET ocr_status = 'PENDING', ocr_next_attempt_at = now()
WHERE requires_ocr;

CREATE INDEX idx_document_pages_ocr_queue
    ON document_pages (ocr_status, ocr_next_attempt_at, document_id, page_number)
    WHERE requires_ocr;

COMMENT ON COLUMN document_pages.ocr_status IS
    'Page OCR lifecycle. ERROR is terminal after the configured attempt limit.';
COMMENT ON COLUMN document_pages.ocr_render_dpi IS
    'Configured PDFium render resolution. OCR boxes are persisted in PDF points, never pixels.';
COMMENT ON COLUMN document_pages.ocr_confidence IS
    'Character-weighted mean Tesseract confidence for the OCR text on this page.';
COMMENT ON CONSTRAINT uq_document_text_blocks_page_method_index ON document_text_blocks IS
    'Block indexes are stable within each extraction method so native and OCR blocks may coexist.';
