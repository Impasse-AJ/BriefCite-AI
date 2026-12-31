# Demo data

Everything here is fictional.

- `case-006/`: eight PDF documents for case `BC-DEMO-006`, a smishing (SMS phishing) bank fraud
  claim. The story is inspired by a public court ruling; people, bank, town, shops and account
  numbers are invented. `DOC-02` is an image without a text layer, so its data can only be read
  through OCR.
- `case-006/generate_*.py`: the scripts that build those PDFs (they need `reportlab` and
  `Pillow`). If you regenerate them, update the hashes in
  `document-worker/evals/real/BC-2024-001.json`.
- `.runtime-documents/`: ignored by Git. Local storage for uploaded files.

The six demo cases are created by the migrations in
`backend/src/main/resources/db/migration/demo`, loaded only with `APP_MODE=demo`.
