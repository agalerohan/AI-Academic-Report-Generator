# System Architecture & Database Design

## 1. High-Level Modular Architecture

```text
React + Vite + Tailwind Frontend (SPA)
   │  JWT Bearer Auth · XHR Upload Progress · Mermaid Live SVG · Embedded PDF Preview
   ▼
FastAPI REST Backend (/api/v1) + Rate Limiter + RBAC Ownership Enforcement
   ├── auth.py          — Registration, JWT Access/Refresh, PBKDF2-SHA256, Privacy Deletion
   ├── templates.py     — Versioned College Template CRUD, File Uploads, Publish/Default
   ├── reports.py       — Mode A CRUD, Group Students, File Inspector, Understanding, Editor & Revisions
   ├── analyzer.py      — Mode B Upload (Preserved Original), Extraction, Analysis, 3-Level Correction & Diffs
   ├── research.py      — Live OpenAlex / Crossref / arXiv Lookup & DOI Verification
   ├── diagrams.py      — 10 Diagram Types (Mermaid + 300-DPI Vector PNG/SVG) & Custom Upload
   ├── exports.py       — Two-Pass Pagination, 17-Point Validation Gate, DOCX/PDF/ZIP Downloads
   ├── jobs.py          — Persistent DB-Backed Background Job Tracking & Resume
   └── admin.py         — Institution Defaults, Academic Years, Users, Masked AI/Storage Config, Error Logs
```

## 2. Relational Database Schema (14 Normalized Tables)
Managed via SQLAlchemy 2.0 ORM and Alembic migrations (`backend/alembic/versions/001_initial_schema.py`), compatible with PostgreSQL 16 (production) and SQLite WAL (local development):

1. `users` — Student & admin accounts, PBKDF2-SHA256 password hashes, PRN/Roll metadata.
2. `template_versions` — Versioned JSONB college template configurations (`DBATU_CSMSS_AIDS_V1`).
3. `system_configs` — Institution defaults, academic years, AI provider settings, storage config.
4. `reports` — Core report metadata, pinned `template_version_id`, understanding JSON, front matter, appendices, verified index JSON, latest validation summary.
5. `report_students` — 1-to-N ordered group members per report.
6. `report_sections` — Chapter/section tree with markdown text, structured tables JSON, equations JSON, page-break flag, and rendered page number.
7. `report_diagrams` — Generated & uploaded figures with chapter-wise `figure_number`, Mermaid code, diagram AST, SVG, stored PNG path, width cap (`<= 5.5"`), and rendered page number.
8. `report_references` — Numbered citations (`citation_key`), verified metadata, DOI, `verification_status`, and pre-formatted IEEE / CSMSS Custom / APA strings.
9. `uploaded_files` — Supporting files and `is_preserved_original` Mode B source files with SHA-256 hashes and extracted inspection summaries.
10. `report_analyses` — Mode B extraction AST, real compliance scores, itemized findings, correction level, and granular approve/reject diff records.
11. `report_revisions` — Full point-in-time JSON snapshots supporting version history & rollback.
12. `export_records` — Audit log & re-downloadable archive of exported DOCX, PDF, Analysis PDF, References, and ZIP packages.
13. `background_jobs` — Persistent async task tracking (`queued`, `running`, `completed`, `failed`, `progress_pct`, `current_step`).
14. `system_error_logs` — Global exception & background job failure capture for administrator review.

## 3. Two-Pass Exact Indexing & Pagination Pipeline
To guarantee zero guessed page numbers and exact consistency between editable DOCX and print-ready PDF:
1. **Pass 1**: Renders all front pages (Cover & Certificates unnumbered; Acknowledgement through Lists in lowercase Roman `i, ii, iii`), Main Chapters I–V (restarting Arabic at `1`), References, and Appendices, recording exact rendered page locations of every heading, figure, and table via `afterFlowable` hooks.
2. **Pass 2 (Convergence)**: Injects finalized TOC, List of Figures, and List of Tables rows and re-renders (repeating a third pass automatically if TOC page count grows by a page).
3. **DOCX Synchronization**: Builds the editable `python-docx` file with matching `w:pgNumType` sections (`lowerRoman` / `decimal`), borderless TOC table, exact verified page labels, and (when LibreOffice is present in Docker/Linux) re-verifies exact rendered page coordinates via PyMuPDF.
4. **Validation Gate**: Runs 17 automated structural, metadata, formatting, citation, image, placeholder, and PyMuPDF rendered-layout checks before download.
