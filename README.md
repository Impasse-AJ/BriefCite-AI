# BriefCite AI

A case workspace for small law firms, with AI summaries in which **every statement links to the
exact passage it comes from**.

![A case summary with a citation open and its verified source passage on the right](docs/images/summary.png)

> **Status:** finished prototype, not in production and never used with real clients. The
> interface is in Spanish because it was designed for Spanish law firms. All the data in this
> repository is fictional.

## The problem

Lawyers receive a case as a pile of emails, PDFs and phone screenshots, and need to know quickly
where it stands. An AI summary without sources doesn't help: they can't rely on it, so they have
to read everything anyway.

## What it does

- **Collects the documents** of each case, uploaded by hand or sent in through an email
  ingestion endpoint.
- **Reads them**, with Spanish OCR for scans and for screenshots pasted inside a text PDF.
- **Tracks the case**: procedural stages, deadlines, pending actions and who everyone is waiting
  for.
- **Writes a cited summary.** Each statement points to a page and a passage.
- **Restricts access per case.** Nobody sees a case they haven't been assigned.

| Dashboard | Documents |
| --- | --- |
| ![Dashboard with upcoming deadlines and pending actions](docs/images/dashboard.png) | ![Documents of a case and their processing status](docs/images/documents.png) |

## How the AI output is checked

The model's answer is never shown as it arrives. The worker checks it first:

1. **Citations must be real.** Each quoted passage has to match the stored text of the document.
2. **Figures must be in the source.** Dates, amounts, percentages and case numbers have to appear
   in the cited passage. If they don't, the statement is marked for review.
3. **Contradictions are shown, not resolved.** When the client and the other side tell different
   stories, the summary presents both versions.
4. **No legal advice.** The system reports; the lawyer decides.
5. **Real cases are blocked by default.** Only demo cases can be sent to an external AI provider.

## Results

Measured on **one** test case: eight documents inspired by a public bank fraud ruling, with the
ruling itself hidden from the model (Claude Opus 5.5).

| Measure | Result |
| --- | --- |
| Citations verified | 160 of 160 |
| Reference facts found | 8 of 8 |
| Statements flagged for human review | 3 of 57 |
| Cost per summary | $0.45 |

The names of the bank, town and shops in the documents were replaced with invented ones after
that run.

**What the metrics missed.** An earlier version scored 132 of 132 verified citations and was
still useless: it copied raw data and never explained the case. Citation metrics don't tell you
whether a text makes sense. Reading the whole summary became part of the acceptance criteria.

## Architecture

```mermaid
flowchart LR
  U[Browser<br>React 19, TypeScript] --> A[API<br>Java 21, Spring Boot 3]
  E[Email intake] --> A
  A --> D[(PostgreSQL 18)]
  A --> F[/Original PDFs/]
  W[Document worker<br>Python 3.12] --> D
  F --> W
  W --> O[Tesseract OCR]
  W --> C[Claude or offline mock]
```

The API and the worker never call each other. PostgreSQL holds the job queue, so a job survives a
restart and only one worker can take it.

| Folder | Contents |
| --- | --- |
| `frontend/` | Web interface |
| `backend/` | API, authentication, permissions, case tracking and migrations |
| `document-worker/` | Text extraction, OCR, summaries, citation checks and evaluations |
| `demo-data/` | Fictional documents to try the app |

## Run it locally

You need Docker with Compose. **Demo mode makes no AI calls and costs nothing**: it uses an offline
generator with fixed templates, so its summaries are simpler than the one in the screenshot.

```bash
cp .env.example .env
for key in POSTGRES_PASSWORD JWT_SECRET INTERNAL_INGESTION_TOKEN ADMIN_INITIAL_PASSWORD; do
  sed -i "s|^$key=.*|$key=$(openssl rand -hex 32)|" .env
done
mkdir -p -m 777 demo-data/.runtime-documents   # local demo only
docker compose up --build -d --wait
grep ADMIN_INITIAL .env                        # email and password to log in
```

On macOS, use `sed -i ''` instead of `sed -i`.

1. Open http://127.0.0.1:8110 and log in.
2. Open case `BC-DEMO-006` and upload the PDFs in `demo-data/case-006/`.
3. When they appear as processed, generate the summary and open any citation.

`docker compose down -v` stops everything and deletes the database.

To use Claude, set `AI_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` in `.env`. Each summary is then
a paid call.

## Tests

```bash
# API: 36 integration tests against a temporary PostgreSQL (needs Docker)
cd backend && mvn test

# Document worker: 457 tests
docker build --target test -t briefcite-worker:test document-worker
docker run --rm --network host -u 0:0 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$PWD/backend:/backend:ro" -v "$PWD/demo-data:/demo-data:ro" \
  briefcite-worker:test python -m pytest -q -p no:cacheprovider

# Interface: browser tests (needs Firefox and geckodriver)
cd frontend && npm ci && cd ..
python3 -m unittest discover -s frontend/tests -p 'test_*_ui.py'
```

## Known limits

- Measured on a single test case. It would need many more before being used in a law firm.
- PDF only.
- No chat and no semantic search across cases.
- The email workflow that calls the ingestion endpoint is not included.

## How it was built

I defined the product, made the decisions, tested it and approved each release. **AI coding agents
wrote most of the code**: one implemented (Codex) and another planned and audited its work
(Claude). Nothing was accepted on an agent's word alone: it had to pass automated tests and a
review by the other agent.

Built by [Abraham Pauta](https://abrahampauta.com), September to November 2026.
