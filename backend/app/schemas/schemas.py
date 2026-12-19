from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, EmailStr, Field, ConfigDict


# --- Auth & User Schemas ---

class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    prn_number: str = ""
    roll_number: str = ""
    department: str = "Department of Artificial Intelligence and Data Science"
    academic_year: str = "2026 – 2027"


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    prn_number: Optional[str] = None
    roll_number: Optional[str] = None
    department: Optional[str] = None
    academic_year: Optional[str] = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    role: str
    prn_number: str
    roll_number: str
    department: str
    academic_year: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Template Schemas ---

class TemplateCreate(BaseModel):
    template_code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=255)
    version: str = Field(min_length=1, max_length=32)
    config_json: dict[str, Any]
    status: str = "draft"


class TemplateUpdate(BaseModel):
    name: Optional[str] = None
    version: Optional[str] = None
    config_json: Optional[dict[str, Any]] = None
    status: Optional[str] = None


class TemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    template_code: str
    name: str
    version: str
    status: str
    is_default: bool
    config_json: dict[str, Any]
    source_files_json: list[Any]
    published_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


# --- Student & Faculty Schemas ---

class StudentItem(BaseModel):
    id: Optional[str] = None
    order_index: int = 0
    salutation: str = "Mr."
    full_name: str = Field(min_length=1, max_length=200)
    prn_number: str = ""
    roll_number: str = ""
    department: str = "Department of Artificial Intelligence and Data Science"
    academic_year: str = "2026 – 2027"
    division: str = ""


class FacultyInfo(BaseModel):
    guide_name: str = ""
    coordinator_name: str = ""
    hod_name: str = ""
    principal_name: str = ""
    college_name: str = ""
    college_short_name: str = ""
    university_name: str = ""
    department_name: str = ""
    place: str = "Chhatrapati Sambhajinagar"


# --- Report Schemas ---

class GenerationOptions(BaseModel):
    report_length: str = "detailed"          # standard | detailed | extended | custom
    min_pages: int = Field(default=40, ge=10, le=150)
    target_pages: int = Field(default=50, ge=15, le=180)
    technical_detail: str = "detailed"       # basic | intermediate | detailed
    enable_diagrams: bool = True
    enable_research: bool = True
    verify_citations: bool = True
    include_source_code_appendix: bool = True
    selected_source_files: list[str] = Field(default_factory=list)
    include_separate_title_page: bool = True


class ReportCreate(BaseModel):
    title: str = Field(min_length=3, max_length=500)
    short_description: str = ""
    domain: str = "Artificial Intelligence and Data Science"
    problem_statement: str = ""
    objectives_json: list[str] = Field(default_factory=list)
    proposed_solution: str = ""
    report_type: str = "btech_mini_project"
    academic_year: str = "2026 – 2027"
    class_label: str = "T.Y. (Artificial Intelligence and Data Science)"
    reference_style: str = "IEEE"
    template_version_id: Optional[str] = None
    students: list[StudentItem] = Field(default_factory=list)
    faculty_info: Optional[FacultyInfo] = None
    generation_options: Optional[GenerationOptions] = None


class ReportUpdate(BaseModel):
    title: Optional[str] = None
    short_description: Optional[str] = None
    domain: Optional[str] = None
    problem_statement: Optional[str] = None
    objectives_json: Optional[list[str]] = None
    proposed_solution: Optional[str] = None
    report_type: Optional[str] = None
    academic_year: Optional[str] = None
    class_label: Optional[str] = None
    reference_style: Optional[str] = None
    faculty_info_json: Optional[dict[str, Any]] = None
    generation_options_json: Optional[dict[str, Any]] = None
    front_matter_json: Optional[dict[str, Any]] = None
    appendices_json: Optional[list[dict[str, Any]]] = None
    students: Optional[list[StudentItem]] = None


class UnderstandingConfirm(BaseModel):
    understanding_json: dict[str, Any]
    confirmed: bool = True


class SectionUpdate(BaseModel):
    section_title: Optional[str] = None
    content_markdown: Optional[str] = None
    tables_json: Optional[list[dict[str, Any]]] = None
    equations_json: Optional[list[dict[str, Any]]] = None
    page_break_before: Optional[bool] = None


class SectionCreate(BaseModel):
    chapter_number: int = Field(ge=1, le=10)
    section_number: str = Field(min_length=1, max_length=32)
    section_title: str = Field(min_length=1, max_length=255)
    level: int = Field(default=3, ge=2, le=3)
    content_markdown: str = ""
    tables_json: list[dict[str, Any]] = Field(default_factory=list)
    equations_json: list[dict[str, Any]] = Field(default_factory=list)
    page_break_before: bool = False


class RegenerateSectionRequest(BaseModel):
    instructions: str = ""
    preserve_tables: bool = True


class DiagramCreateRequest(BaseModel):
    chapter_number: int = 3
    section_number: str = "3.2"
    diagram_type: str = "architecture"  # architecture | flowchart | dfd | use_case | sequence | activity | class | er | ml_workflow | chart
    title: str = Field(min_length=2, max_length=255)
    caption: Optional[str] = None
    prompt_notes: str = ""
    mermaid_code: Optional[str] = None
    spec_json: Optional[dict[str, Any]] = None
    width_in: float = Field(default=5.2, ge=1.5, le=5.6)


class DiagramUpdateRequest(BaseModel):
    title: Optional[str] = None
    caption: Optional[str] = None
    chapter_number: Optional[int] = None
    section_number: Optional[str] = None
    mermaid_code: Optional[str] = None
    spec_json: Optional[dict[str, Any]] = None
    width_in: Optional[float] = Field(default=None, ge=1.5, le=5.6)


class ReferenceCreateRequest(BaseModel):
    authors: str
    title: str
    venue: str = ""
    publisher: str = ""
    year: str = ""
    volume: str = ""
    issue: str = ""
    pages: str = ""
    doi: str = ""
    url: str = ""
    source_db: str = "manual"
    abstract_snippet: str = ""


class ReferenceSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    limit: int = Field(default=10, ge=1, le=25)
    year_from: Optional[int] = None


class CorrectionRequest(BaseModel):
    correction_level: str = Field(default="formatting_and_structure")  # formatting_only | formatting_and_structure | complete
    preserve_original_content: bool = True
    target_template_version_id: Optional[str] = None


class ChangeDecisionRequest(BaseModel):
    decisions: dict[str, str]  # {change_id: "approved" | "rejected"}


class AdminUserUpdate(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None
    department: Optional[str] = None


class SystemConfigUpdate(BaseModel):
    value_json: dict[str, Any]
