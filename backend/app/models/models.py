import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(200), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), default="student", nullable=False, index=True)  # student | admin
    prn_number = Column(String(64), default="", nullable=False)
    roll_number = Column(String(64), default="", nullable=False)
    department = Column(String(200), default="Department of Artificial Intelligence and Data Science", nullable=False)
    academic_year = Column(String(64), default="2026 – 2027", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    reports = relationship("Report", back_populates="owner", cascade="all, delete-orphan")


class TemplateVersion(Base):
    __tablename__ = "template_versions"

    id = Column(String(36), primary_key=True, default=_uuid)
    template_code = Column(String(80), index=True, nullable=False)
    name = Column(String(255), nullable=False)
    version = Column(String(32), nullable=False)
    status = Column(String(32), default="draft", nullable=False, index=True)  # draft | approved | archived
    is_default = Column(Boolean, default=False, nullable=False, index=True)
    config_json = Column(JSON, nullable=False)
    source_files_json = Column(JSON, default=list, nullable=False)
    created_by_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class SystemConfig(Base):
    __tablename__ = "system_configs"

    key = Column(String(100), primary_key=True)
    value_json = Column(JSON, nullable=False, default=dict)
    updated_by_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class Report(Base):
    __tablename__ = "reports"

    id = Column(String(36), primary_key=True, default=_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    template_version_id = Column(String(36), ForeignKey("template_versions.id", ondelete="RESTRICT"), nullable=False)
    mode = Column(String(24), default="create", nullable=False, index=True)  # create | improve
    status = Column(String(32), default="draft", nullable=False, index=True)
    report_type = Column(String(64), default="btech_mini_project", nullable=False)

    title = Column(String(500), nullable=False)
    short_description = Column(Text, default="", nullable=False)
    domain = Column(String(200), default="Artificial Intelligence and Data Science", nullable=False)
    problem_statement = Column(Text, default="", nullable=False)
    objectives_json = Column(JSON, default=list, nullable=False)
    proposed_solution = Column(Text, default="", nullable=False)
    academic_year = Column(String(64), default="2026 – 2027", nullable=False)
    class_label = Column(String(128), default="T.Y. (Artificial Intelligence and Data Science)", nullable=False)
    reference_style = Column(String(32), default="IEEE", nullable=False)

    faculty_info_json = Column(JSON, default=dict, nullable=False)
    generation_options_json = Column(JSON, default=dict, nullable=False)
    understanding_json = Column(JSON, default=dict, nullable=False)
    understanding_confirmed = Column(Boolean, default=False, nullable=False)
    front_matter_json = Column(JSON, default=dict, nullable=False)
    appendices_json = Column(JSON, default=list, nullable=False)
    index_data_json = Column(JSON, default=dict, nullable=False)
    validation_result_json = Column(JSON, default=dict, nullable=False)

    page_count = Column(Integer, default=0, nullable=False)
    current_version_num = Column(Integer, default=1, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    owner = relationship("User", back_populates="reports")
    template_version = relationship("TemplateVersion")
    students = relationship("ReportStudent", back_populates="report", cascade="all, delete-orphan", order_by="ReportStudent.order_index")
    sections = relationship("ReportSection", back_populates="report", cascade="all, delete-orphan", order_by="ReportSection.order_index")
    diagrams = relationship("ReportDiagram", back_populates="report", cascade="all, delete-orphan", order_by="ReportDiagram.order_index")
    references = relationship("ReportReference", back_populates="report", cascade="all, delete-orphan", order_by="ReportReference.citation_key")
    uploaded_files = relationship("UploadedFile", back_populates="report", cascade="all, delete-orphan")
    analyses = relationship("ReportAnalysis", back_populates="report", cascade="all, delete-orphan")
    revisions = relationship("ReportRevision", back_populates="report", cascade="all, delete-orphan", order_by="ReportRevision.version_num.desc()")
    exports = relationship("ExportRecord", back_populates="report", cascade="all, delete-orphan", order_by="ExportRecord.created_at.desc()")


class ReportStudent(Base):
    __tablename__ = "report_students"

    id = Column(String(36), primary_key=True, default=_uuid)
    report_id = Column(String(36), ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    order_index = Column(Integer, default=0, nullable=False)
    salutation = Column(String(16), default="Mr.", nullable=False)
    full_name = Column(String(200), nullable=False)
    prn_number = Column(String(64), default="", nullable=False)
    roll_number = Column(String(64), default="", nullable=False)
    department = Column(String(200), default="Department of Artificial Intelligence and Data Science", nullable=False)
    academic_year = Column(String(64), default="2026 – 2027", nullable=False)
    division = Column(String(32), default="", nullable=False)

    report = relationship("Report", back_populates="students")


class ReportSection(Base):
    __tablename__ = "report_sections"

    id = Column(String(36), primary_key=True, default=_uuid)
    report_id = Column(String(36), ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    chapter_number = Column(Integer, nullable=False, index=True)
    chapter_roman = Column(String(16), nullable=False)
    chapter_title = Column(String(255), nullable=False)
    section_number = Column(String(32), nullable=False)
    section_title = Column(String(255), nullable=False)
    level = Column(Integer, default=2, nullable=False)  # 2=section, 3=subsection
    order_index = Column(Integer, default=0, nullable=False)
    content_markdown = Column(Text, default="", nullable=False)
    tables_json = Column(JSON, default=list, nullable=False)
    equations_json = Column(JSON, default=list, nullable=False)
    page_break_before = Column(Boolean, default=False, nullable=False)
    rendered_page = Column(Integer, nullable=True)
    ai_generated = Column(Boolean, default=False, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    report = relationship("Report", back_populates="sections")


class ReportDiagram(Base):
    __tablename__ = "report_diagrams"

    id = Column(String(36), primary_key=True, default=_uuid)
    report_id = Column(String(36), ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    chapter_number = Column(Integer, default=3, nullable=False)
    section_number = Column(String(32), default="3.2", nullable=False)
    figure_number = Column(String(32), default="3.1", nullable=False)
    diagram_type = Column(String(64), default="architecture", nullable=False)
    title = Column(String(255), nullable=False)
    caption = Column(String(500), nullable=False)
    mermaid_code = Column(Text, default="", nullable=False)
    spec_json = Column(JSON, default=dict, nullable=False)
    svg_content = Column(Text, default="", nullable=False)
    image_storage_path = Column(String(500), default="", nullable=False)
    width_in = Column(Float, default=5.2, nullable=False)
    rendered_page = Column(Integer, nullable=True)
    order_index = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    report = relationship("Report", back_populates="diagrams")


class ReportReference(Base):
    __tablename__ = "report_references"

    id = Column(String(36), primary_key=True, default=_uuid)
    report_id = Column(String(36), ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    citation_key = Column(Integer, nullable=False)
    authors = Column(String(500), default="", nullable=False)
    title = Column(String(500), nullable=False)
    venue = Column(String(300), default="", nullable=False)
    publisher = Column(String(200), default="", nullable=False)
    year = Column(String(16), default="", nullable=False)
    volume = Column(String(64), default="", nullable=False)
    issue = Column(String(64), default="", nullable=False)
    pages = Column(String(64), default="", nullable=False)
    doi = Column(String(255), default="", nullable=False)
    url = Column(String(500), default="", nullable=False)
    source_db = Column(String(64), default="manual", nullable=False)
    verification_status = Column(String(64), default="needs_manual_verification", nullable=False)
    verification_notes = Column(Text, default="", nullable=False)
    abstract_snippet = Column(Text, default="", nullable=False)
    formatted_ieee = Column(Text, default="", nullable=False)
    formatted_apa = Column(Text, default="", nullable=False)
    formatted_custom = Column(Text, default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    report = relationship("Report", back_populates="references")


class UploadedFile(Base):
    __tablename__ = "uploaded_files"

    id = Column(String(36), primary_key=True, default=_uuid)
    report_id = Column(String(36), ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(64), default="other", nullable=False)
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    mime_type = Column(String(128), default="application/octet-stream", nullable=False)
    size_bytes = Column(Integer, default=0, nullable=False)
    sha256_hash = Column(String(64), default="", nullable=False)
    is_preserved_original = Column(Boolean, default=False, nullable=False)
    extracted_summary_json = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    report = relationship("Report", back_populates="uploaded_files")


class ReportAnalysis(Base):
    __tablename__ = "report_analyses"

    id = Column(String(36), primary_key=True, default=_uuid)
    report_id = Column(String(36), ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    source_file_id = Column(String(36), ForeignKey("uploaded_files.id", ondelete="SET NULL"), nullable=True)
    extraction_method = Column(String(32), default="python_docx", nullable=False)
    ocr_used = Column(Boolean, default=False, nullable=False)
    extracted_structure_json = Column(JSON, default=dict, nullable=False)
    scores_json = Column(JSON, default=dict, nullable=False)
    findings_json = Column(JSON, default=list, nullable=False)
    correction_level = Column(String(64), default="formatting_and_structure", nullable=False)
    changes_json = Column(JSON, default=list, nullable=False)
    corrections_applied_json = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    report = relationship("Report", back_populates="analyses")


class ReportRevision(Base):
    __tablename__ = "report_revisions"

    id = Column(String(36), primary_key=True, default=_uuid)
    report_id = Column(String(36), ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    version_num = Column(Integer, nullable=False)
    summary = Column(String(300), default="Manual save", nullable=False)
    snapshot_json = Column(JSON, nullable=False)
    created_by_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    report = relationship("Report", back_populates="revisions")


class ExportRecord(Base):
    __tablename__ = "export_records"

    id = Column(String(36), primary_key=True, default=_uuid)
    report_id = Column(String(36), ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    export_type = Column(String(32), nullable=False)  # docx | pdf | analysis_pdf | references_bib | archive_zip
    filename = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    size_bytes = Column(Integer, default=0, nullable=False)
    validation_status = Column(String(24), default="WARNING", nullable=False)
    page_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    report = relationship("Report", back_populates="exports")


class BackgroundJob(Base):
    __tablename__ = "background_jobs"

    id = Column(String(36), primary_key=True, default=_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    report_id = Column(String(36), ForeignKey("reports.id", ondelete="CASCADE"), nullable=True, index=True)
    job_type = Column(String(64), nullable=False, index=True)
    status = Column(String(32), default="queued", nullable=False, index=True)
    progress_pct = Column(Integer, default=0, nullable=False)
    current_step = Column(String(255), default="Queued", nullable=False)
    result_json = Column(JSON, default=dict, nullable=False)
    error_message = Column(Text, default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)


class SystemErrorLog(Base):
    __tablename__ = "system_error_logs"

    id = Column(String(36), primary_key=True, default=_uuid)
    level = Column(String(24), default="ERROR", nullable=False)
    module = Column(String(120), default="app", nullable=False)
    endpoint = Column(String(255), default="", nullable=False)
    user_id = Column(String(36), nullable=True)
    message = Column(Text, nullable=False)
    traceback_text = Column(Text, default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
