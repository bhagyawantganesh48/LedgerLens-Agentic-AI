# LedgerLens — Agentic AI Invoice Processing

LedgerLens is a local-first Streamlit application for invoice intake, extraction, review, financial analysis, and auditable agent-assisted operations. The internship project PDF was not present in the supplied workspace when this implementation was created. This README and the implementation therefore follow the detailed requirements provided in the project request; map any PDF-specific items when that source is supplied.

## Features

- PDF text extraction with PyMuPDF; image and scanned PDF OCR with Tesseract.
- Optional Groq extraction through the OpenAI-compatible API. Deterministic text parsing remains available without credentials.
- Normalized invoice records, field validation, arithmetic checks, rule-based expense categories, duplicate candidates, and explainable anomaly flags.
- Batch uploads, invoice search/detail/correction, human review queue, and audit events.
- Finance Assistant that retrieves invoice records and local policy text; agent workspace selects visible calculation, validation, anomaly, summary, and search tools.
- Streamlit KPI dashboard, Plotly spending charts, and CSV exports.
- Downloadable, inactive n8n webhook templates for intake and review notification.
- SQLite development storage. No payment authorization is implemented.

## Architecture

`app.py` is the Streamlit presentation layer. `src/ledgerlens/services` contains extraction, validation, categorization, anomaly, and retrieval logic. `database/store.py` owns SQLite persistence and audit/review records. `agents/tools.py` provides deterministic tools and staged corrections. `workflows/` contains importable n8n JSON templates. Tests exercise core services and persistence.

## Requirements and setup

Python 3.10+ and the Tesseract OCR system binary are required for image OCR. PDF text extraction works through the PyMuPDF Python package. On Debian/Ubuntu install Tesseract with `sudo apt-get install tesseract-ocr`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

SQLite is created at `data/ledgerlens.sqlite3` by default. Set `LEDGERLENS_DB_PATH` to change it. The database is gitignored.

## Environment and credentials

For local use, set `GROQ_API_KEY` in your shell or add it to `.streamlit/secrets.toml` (this file is gitignored). `GROQ_MODEL` and `GROQ_BASE_URL` can override defaults. The local Finance Assistant uses retrieval over invoice records and `.txt` files placed in `data/knowledge/`; it does not require an LLM key. For Streamlit Community Cloud, enter `GROQ_API_KEY` and optional model settings under **App settings → Secrets**. Never commit secrets or invoice files.

`DATABASE_URL` is reserved for a future hosted PostgreSQL/Supabase adapter. Current persistence is SQLite; hosted database support is not implemented in this version.

## n8n setup

Import JSON files from `workflows/` into n8n. Set webhook authentication and any deployment-specific URLs in n8n, then test before activating. The provided intake template validates an incoming `file_url` payload and acknowledges that work is queued; it does not itself transfer files into the Streamlit process. The review template routes high-severity review events for downstream notification nodes you configure.

## Testing

```bash
pytest -q
```

Tests cover text extraction parsing, required fields, arithmetic, duplicates, categorization, anomaly flags, database/audit operations, agent tools, and batch persistence. OCR integration against real scanned files depends on the local Tesseract binary.

## Deployment: Streamlit Community Cloud

Push the reviewed repository to GitHub, choose **Create app** in Streamlit Community Cloud, select the repository, branch, and `app.py`. `requirements.txt`, `packages.txt`, and `.streamlit/config.toml` are included. Add secrets through the Cloud app settings, not in the repository. Community Cloud storage is ephemeral; use a durable hosted database adapter before relying on it for production records. Keep invoice data out of sample/public repositories.

## Screenshots

**Placeholder — no screenshots captured yet.** Add reviewed screenshots of Overview, Upload & process, and Agent workspace here before public release.

## Safety and limitations

Automated flags are review signals and do not establish authenticity or fraud. The app never authorizes payments. Regex-based extraction can miss varied invoice layouts; verify fields before relying on totals. The included retrieval is lightweight lexical matching, not FAISS/Chroma vector search. Supabase/PostgreSQL, authenticated multi-user access, production retention controls, and direct n8n-to-app file transfer require additional deployment work. Tesseract language packs beyond the default may need installation.

## License

MIT License. See [LICENSE](LICENSE).

## GitHub publishing (manual, after review)

1. Create a **public** repository named `LedgerLens-Agentic-AI` under your chosen GitHub account or organization.
2. Review the staged files and confirm there are no `.env` files, real invoices, or SQLite databases (`git status --ignored`).
3. From this project directory run:

   ```bash
   git init
   git add .
   git commit -m "Build LedgerLens invoice processing app"
   git branch -M main
   git remote add origin https://github.com/OWNER/LedgerLens-Agentic-AI.git
   git push -u origin main
   ```

Replace `OWNER` with the intended account. These commands are provided for the owner to run after reviewing; nothing is published by this project setup.
