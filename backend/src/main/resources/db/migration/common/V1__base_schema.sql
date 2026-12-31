CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email varchar(320) NOT NULL,
    password_hash varchar(100) NOT NULL,
    name varchar(200) NOT NULL,
    role varchar(16) NOT NULL CHECK (role IN ('ADMIN', 'LAWYER')),
    enabled boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_users_email_lower ON users (lower(email));

CREATE TABLE clients (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    reference varchar(64) NOT NULL UNIQUE,
    first_name varchar(120) NOT NULL,
    last_name varchar(120) NOT NULL,
    email varchar(320),
    phone varchar(40),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE cases (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    reference varchar(64) NOT NULL,
    client_id uuid NOT NULL REFERENCES clients(id),
    title varchar(255) NOT NULL,
    case_type varchar(64) NOT NULL,
    status varchar(32) NOT NULL,
    description text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_cases_reference ON cases (reference);
CREATE INDEX idx_cases_client_id ON cases (client_id);

CREATE TABLE documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id uuid NOT NULL REFERENCES cases(id),
    original_filename varchar(255) NOT NULL,
    stored_filename varchar(255) NOT NULL,
    mime_type varchar(255) NOT NULL,
    file_size bigint NOT NULL CHECK (file_size >= 0),
    sha256 varchar(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    storage_path text NOT NULL,
    source varchar(32) NOT NULL,
    status varchar(32) NOT NULL,
    page_count integer CHECK (page_count >= 0),
    ocr_used boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    processed_at timestamptz,
    CONSTRAINT uq_documents_case_sha256 UNIQUE (case_id, sha256)
);
CREATE INDEX idx_documents_case_id ON documents (case_id);
