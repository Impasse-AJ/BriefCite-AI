CREATE TABLE document_pages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number integer NOT NULL CHECK (page_number >= 1),
    width_pt numeric(10,3) NOT NULL CHECK (width_pt > 0),
    height_pt numeric(10,3) NOT NULL CHECK (height_pt > 0),
    char_count integer NOT NULL CHECK (char_count >= 0),
    has_text_layer boolean NOT NULL,
    requires_ocr boolean NOT NULL,
    image_area_ratio numeric(6,5) NOT NULL CHECK (image_area_ratio BETWEEN 0 AND 1),
    text text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_document_pages_document_number UNIQUE (document_id, page_number)
);

COMMENT ON COLUMN document_pages.width_pt IS
    'PDF points. Page and text-block coordinates use an origin at the top left.';
COMMENT ON COLUMN document_pages.height_pt IS
    'PDF points. OCR pixels must be converted with pt = px * 72 / dpi.';
COMMENT ON COLUMN document_pages.image_area_ratio IS
    'Fraction from 0 to 1 of the page covered by the union of embedded-image rectangles.';

CREATE TABLE document_text_blocks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    page_id uuid NOT NULL REFERENCES document_pages(id) ON DELETE CASCADE,
    block_index integer NOT NULL CHECK (block_index >= 0),
    text text NOT NULL,
    x_min numeric(10,3) NOT NULL CHECK (x_min >= 0),
    y_min numeric(10,3) NOT NULL CHECK (y_min >= 0),
    x_max numeric(10,3) NOT NULL CHECK (x_max >= x_min),
    y_max numeric(10,3) NOT NULL CHECK (y_max >= y_min),
    extraction_method varchar(16) NOT NULL
        CHECK (extraction_method IN ('NATIVE', 'OCR', 'VISION')),
    confidence numeric(5,2) CHECK (confidence BETWEEN 0 AND 100),
    verified boolean NOT NULL DEFAULT false,
    CONSTRAINT uq_document_text_blocks_page_index UNIQUE (page_id, block_index)
);

COMMENT ON TABLE document_text_blocks IS
    'Text lines ordered for reading; coordinates are PDF points from the top-left origin.';

ALTER TABLE documents
    ADD COLUMN processing_started_at timestamptz,
    ADD COLUMN processing_error text,
    ADD COLUMN processing_attempts integer NOT NULL DEFAULT 0,
    ADD CONSTRAINT ck_documents_processing_attempts CHECK (processing_attempts >= 0);
