ALTER TABLE document_pages
    ADD COLUMN ocr_reason varchar(32),
    ADD CONSTRAINT ck_document_pages_ocr_reason
        CHECK (ocr_reason IS NULL OR ocr_reason IN (
            'NO_NATIVE_TEXT',
            'IMAGE_WITHOUT_NATIVE_TEXT'
        ));

COMMENT ON COLUMN document_pages.ocr_reason IS
    'Rule that queued OCR: insufficient native text or a large image without native text over it. Null also covers pages processed before V5.';
