"""Initial schema for AI Academic Report Generator

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa

revision = "001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="student"),
        sa.Column("prn_number", sa.String(64), nullable=False, server_default=""),
        sa.Column("roll_number", sa.String(64), nullable=False, server_default=""),
        sa.Column("department", sa.String(200), nullable=False, server_default=""),
        sa.Column("academic_year", sa.String(64), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role", "users", ["role"])

    op.create_table(
        "template_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("template_code", sa.String(80), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("is_default", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("config_json", sa.JSON, nullable=False),
        sa.Column("source_files_json", sa.JSON, nullable=False),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_by_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "system_configs",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value_json", sa.JSON, nullable=False),
        sa.Column("updated_by_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "reports",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("template_version_id", sa.String(36), sa.ForeignKey("template_versions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("mode", sa.String(24), nullable=False, server_default="create"),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("report_type", sa.String(64), nullable=False, server_default="btech_mini_project"),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("short_description", sa.Text, nullable=False, server_default=""),
        sa.Column("domain", sa.String(200), nullable=False, server_default=""),
        sa.Column("problem_statement", sa.Text, nullable=False, server_default=""),
        sa.Column("objectives_json", sa.JSON, nullable=False),
        sa.Column("proposed_solution", sa.Text, nullable=False, server_default=""),
        sa.Column("academic_year", sa.String(64), nullable=False, server_default=""),
        sa.Column("class_label", sa.String(128), nullable=False, server_default=""),
        sa.Column("reference_style", sa.String(32), nullable=False, server_default="IEEE"),
        sa.Column("faculty_info_json", sa.JSON, nullable=False),
        sa.Column("understanding_json", sa.JSON, nullable=False),
        sa.Column("understanding_confirmed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("front_matter_json", sa.JSON, nullable=False),
        sa.Column("appendices_json", sa.JSON, nullable=False),
        sa.Column("index_data_json", sa.JSON, nullable=False),
        sa.Column("validation_result_json", sa.JSON, nullable=False),
        sa.Column("page_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("current_version_num", sa.Integer, nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "report_students",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_index", sa.Integer, nullable=False, server_default="0"),
        sa.Column("salutation", sa.String(16), nullable=False, server_default="Mr."),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("prn_number", sa.String(64), nullable=False, server_default=""),
        sa.Column("roll_number", sa.String(64), nullable=False, server_default=""),
        sa.Column("department", sa.String(200), nullable=False, server_default=""),
        sa.Column("academic_year", sa.String(64), nullable=False, server_default=""),
        sa.Column("division", sa.String(32), nullable=False, server_default=""),
    )

    op.create_table(
        "report_sections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chapter_number", sa.Integer, nullable=False),
        sa.Column("chapter_roman", sa.String(16), nullable=False),
        sa.Column("chapter_title", sa.String(255), nullable=False),
        sa.Column("section_number", sa.String(32), nullable=False),
        sa.Column("section_title", sa.String(255), nullable=False),
        sa.Column("level", sa.Integer, nullable=False, server_default="2"),
        sa.Column("order_index", sa.Integer, nullable=False, server_default="0"),
        sa.Column("content_markdown", sa.Text, nullable=False, server_default=""),
        sa.Column("tables_json", sa.JSON, nullable=False),
        sa.Column("equations_json", sa.JSON, nullable=False),
        sa.Column("page_break_before", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("rendered_page", sa.Integer),
        sa.Column("ai_generated", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "report_diagrams",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chapter_number", sa.Integer, nullable=False, server_default="3"),
        sa.Column("section_number", sa.String(32), nullable=False, server_default="3.2"),
        sa.Column("figure_number", sa.String(32), nullable=False, server_default="3.1"),
        sa.Column("diagram_type", sa.String(64), nullable=False, server_default="architecture"),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("caption", sa.String(500), nullable=False),
        sa.Column("mermaid_code", sa.Text, nullable=False, server_default=""),
        sa.Column("spec_json", sa.JSON, nullable=False),
        sa.Column("svg_content", sa.Text, nullable=False, server_default=""),
        sa.Column("image_storage_path", sa.String(500), nullable=False, server_default=""),
        sa.Column("width_in", sa.Float, nullable=False, server_default="5.2"),
        sa.Column("rendered_page", sa.Integer),
        sa.Column("order_index", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "report_references",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("citation_key", sa.Integer, nullable=False),
        sa.Column("authors", sa.String(500), nullable=False, server_default=""),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("venue", sa.String(300), nullable=False, server_default=""),
        sa.Column("publisher", sa.String(200), nullable=False, server_default=""),
        sa.Column("year", sa.String(16), nullable=False, server_default=""),
        sa.Column("volume", sa.String(64), nullable=False, server_default=""),
        sa.Column("issue", sa.String(64), nullable=False, server_default=""),
        sa.Column("pages", sa.String(64), nullable=False, server_default=""),
        sa.Column("doi", sa.String(255), nullable=False, server_default=""),
        sa.Column("url", sa.String(500), nullable=False, server_default=""),
        sa.Column("source_db", sa.String(64), nullable=False, server_default="manual"),
        sa.Column("verification_status", sa.String(64), nullable=False, server_default="needs_manual_verification"),
        sa.Column("verification_notes", sa.Text, nullable=False, server_default=""),
        sa.Column("abstract_snippet", sa.Text, nullable=False, server_default=""),
        sa.Column("formatted_ieee", sa.Text, nullable=False, server_default=""),
        sa.Column("formatted_apa", sa.Text, nullable=False, server_default=""),
        sa.Column("formatted_custom", sa.Text, nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "uploaded_files",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(64), nullable=False, server_default="other"),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("stored_path", sa.String(500), nullable=False),
        sa.Column("mime_type", sa.String(128), nullable=False, server_default="application/octet-stream"),
        sa.Column("size_bytes", sa.Integer, nullable=False, server_default="0"),
        sa.Column("sha256_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column("is_preserved_original", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("extracted_summary_json", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "report_analyses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_file_id", sa.String(36), sa.ForeignKey("uploaded_files.id", ondelete="SET NULL")),
        sa.Column("extraction_method", sa.String(32), nullable=False, server_default="python_docx"),
        sa.Column("ocr_used", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("extracted_structure_json", sa.JSON, nullable=False),
        sa.Column("scores_json", sa.JSON, nullable=False),
        sa.Column("findings_json", sa.JSON, nullable=False),
        sa.Column("correction_level", sa.String(64), nullable=False, server_default="formatting_and_structure"),
        sa.Column("changes_json", sa.JSON, nullable=False),
        sa.Column("corrections_applied_json", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "report_revisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_num", sa.Integer, nullable=False),
        sa.Column("summary", sa.String(300), nullable=False, server_default="Manual save"),
        sa.Column("snapshot_json", sa.JSON, nullable=False),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "export_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("export_type", sa.String(32), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("stored_path", sa.String(500), nullable=False),
        sa.Column("size_bytes", sa.Integer, nullable=False, server_default="0"),
        sa.Column("validation_status", sa.String(24), nullable=False, server_default="WARNING"),
        sa.Column("page_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "background_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_id", sa.String(36), sa.ForeignKey("reports.id", ondelete="CASCADE")),
        sa.Column("job_type", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("progress_pct", sa.Integer, nullable=False, server_default="0"),
        sa.Column("current_step", sa.String(255), nullable=False, server_default="Queued"),
        sa.Column("result_json", sa.JSON, nullable=False),
        sa.Column("error_message", sa.Text, nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )

    op.create_table(
        "system_error_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("level", sa.String(24), nullable=False, server_default="ERROR"),
        sa.Column("module", sa.String(120), nullable=False, server_default="app"),
        sa.Column("endpoint", sa.String(255), nullable=False, server_default=""),
        sa.Column("user_id", sa.String(36)),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("traceback_text", sa.Text, nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    for tbl in [
        "system_error_logs", "background_jobs", "export_records", "report_revisions",
        "report_analyses", "uploaded_files", "report_references", "report_diagrams",
        "report_sections", "report_students", "reports", "system_configs",
        "template_versions", "users",
    ]:
        op.drop_table(tbl)
