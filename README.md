# AI Academic Report Generator — College Format Creation & Correction Platform

A full-stack academic documentation platform built for college engineering students (**CSMSS Chh. Shahu College of Engineering, Chhatrapati Sambhajinagar — Dr. Babasaheb Ambedkar Technological University, Lonere**) to:

1. **Mode A — Create Complete Project Reports**: Generate complete, college-compliant academic project reports (Front Pages, Chapters I–V, Technical Diagrams, Tables, Equations, Verified Academic References, Two-Pass Paginated TOC/LOF/LOT) from a project title, description, student/faculty details, and supporting files.
2. **Mode B — Analyze, Correct & Format Existing Reports**: Upload an existing DOCX or PDF (including scanned image-based PDFs via built-in OCR), inspect real calculated compliance scores across 6 categories, apply 3 selectable correction levels while preserving original student technical work, review before/after diffs with per-change Approve / Keep Original controls, and export submission-ready DOCX & PDF files.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons, Mermaid |
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 |
| **Database** | PostgreSQL 16 (production via Docker) / SQLite WAL (zero-config local dev) |
| **Document Engine** | `python-docx`, PyMuPDF (`pymupdf`), ReportLab Platypus (two-pass A4 pagination), LibreOffice Headless (Docker/optional) |
| **OCR Engine** | RapidOCR ONNX (offline zero-binary) + Tesseract OCR fallback |
| **Diagrams** | Mermaid (live editor preview) + 300-DPI Matplotlib/Vector PNG & SVG generator |
| **Research Engine** | Live OpenAlex, Crossref DOI Registry, and arXiv REST APIs (zero fabricated papers) |
| **AI / LLM** | Configurable Google Gemini, OpenAI, OpenAI-compatible/Ollama, plus deterministic project-grounded offline engine |

---

## Local Development Setup

### 1. Environment Configuration
Copy `.env.example` to `.env` in the repository root and configure optional LLM keys (`GEMINI_API_KEY` or `OPENAI_API_KEY`):
```powershell
Copy-Item .env.example .env
```

### 2. Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Interactive OpenAPI / Swagger Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/health`

### 3. Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run dev
```
- Application URL: `http://localhost:5173`

### 4. Default Administrator Bootstrap Credentials (Local Dev)
- Email: `admin@csmss.edu.in` (override via `DEFAULT_ADMIN_EMAIL`)
- Password: `Admin@12345` (override via `DEFAULT_ADMIN_PASSWORD` before deploying!)

---

## Production Deployment (Docker Compose + PostgreSQL + LibreOffice)

```bash
cp .env.example .env
# Edit .env with strong SECRET_KEY, POSTGRES_PASSWORD, DEFAULT_ADMIN_PASSWORD, and LLM API keys
docker compose up -d --build
```
- Web Application: `http://localhost:8080`
- Backend API & Swagger: `http://localhost:8000/docs`

---

## Running Automated QA Tests

```powershell
cd backend
.\.venv\Scripts\pytest -v
```

---

## Documentation
- [System Architecture & Database Design](docs/ARCHITECTURE.md)
- [Administrator Setup Guide](docs/ADMIN_GUIDE.md)
- [Student User Guide](docs/USER_GUIDE.md)
