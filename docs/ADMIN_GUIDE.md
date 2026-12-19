# Administrator Setup & Operations Guide

## 1. Initial Access & Security Hardening
1. Before production deployment, set strong values in `.env` for:
   - `SECRET_KEY` (64+ random hex characters)
   - `DATABASE_URL` (PostgreSQL connection string)
   - `DEFAULT_ADMIN_EMAIL` and `DEFAULT_ADMIN_PASSWORD`
2. Sign in to the application and click **Administrator Panel** in the left navigation bar.

## 2. Managing College Templates & Formatting Rules
All formatting rules are stored as versioned JSON configurations in PostgreSQL (`template_versions` table) — never hardcoded.
1. Navigate to **Administrator Panel → Templates & Formatting**.
2. Select an existing version to inspect or edit:
   - `page_setup`: A4 dimensions & margins (`left: 1.5"`, `right/top/bottom: 1.0"`).
   - `typography`: Times New Roman, chapter title (14 pt Bold Center), section (12 pt Bold Left), subsection (12 pt Italic Left), body (12 pt Justified, 1.5 line spacing, 0.5 cm first-line indent), table captions above (12 pt Bold), figure captions below (12 pt Normal).
   - `front_pages`: Toggle `include_separate_title_page` (`true`/`false`), institutional wording templates, and logos.
   - `chapters`: Official 5-chapter structure and section directives.
   - `report_profiles`: Target page counts and group-size recommendations (`btech_mini_project`, `btech_major_project`, `mtech_project`).
3. Click **Upload Template Doc** to archive new official college `.docx`/`.pdf`/`.pptx` reference files against a template version.
4. Click **+ New Version** to draft a new version, then **Publish & Set Default**.
   - **Version Preservation Guarantee**: Existing student reports retain their pinned template version unless a student explicitly opts to upgrade.

## 3. Institution Defaults & Academic Years
Under **Institution & Years**, update University Name, College Name, Department Name, HOD (`Dr. S. R. Zanwar`), Principal (`Dr. G. B. Dongre`), Project Coordinator (`Dr. V. S. Karwande`), and available Academic Years. These defaults automatically pre-populate every new student report.

## 4. AI Provider & Storage Configuration
Under **AI & Storage Config**:
- Select `auto`, `gemini`, `openai`, `openai_compatible` (e.g., local Ollama/vLLM), or `deterministic`.
- API keys are stored strictly server-side, masked on read (`••••XXXX`), and never sent to student browsers.
- `Allow uploaded reports for model training` defaults to **OFF** to protect student intellectual property.

## 5. User Management & System Error Monitoring
- **Users & Roles**: Promote faculty/coordinators to `admin`, or deactivate accounts.
- **System Errors**: Review captured backend exceptions and background job failures with timestamps and stack traces.
- **Database Backups**: Schedule `pg_dump` backups on the PostgreSQL `reportgen` database and regular snapshots of `backend/storage` (or S3 bucket).
