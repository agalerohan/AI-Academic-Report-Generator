import io
import zipfile
from concurrent.futures import ThreadPoolExecutor

import pymupdf as fitz
import pytest
from docx import Document
from docx.shared import Inches, Pt
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.core.config import get_settings
from app.main import app

settings = get_settings()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_sample_png(width=900, height=450, text="Sample System Diagram") -> bytes:
    img = Image.new("RGB", (width, height), color=(248, 250, 252))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, width - 20, height - 20], outline=(15, 41, 66), width=4)
    draw.text((60, height // 2 - 12), text, fill=(15, 41, 66))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_badly_formatted_docx() -> bytes:
    """Create a realistic incorrectly formatted student DOCX to thoroughly test Mode B."""
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)   # Wrong: US Letter instead of A4
    sec.page_height = Inches(11.0)
    sec.left_margin = Inches(0.75)  # Wrong: 0.75 instead of 1.5
    sec.right_margin = Inches(0.6)  # Wrong: 0.6 instead of 1.0

    h = doc.add_heading("CHAPTER I - INTRODUCTION", level=1)
    for r in h.runs:
        r.font.name = "Arial"
        r.font.size = Pt(18)

    doc.add_heading("1.1 Introduction", level=2)
    dup_para = (
        "We propose a smart predictive analytics engine for campus energy forecasting using deep neural networks. "
        "Our system achieves reliable hourly predictions across multiple engineering buildings without manual tuning."
    )
    for txt in (dup_para, dup_para, "Our unique verified experimental benchmark recorded 93.4% accuracy on the campus test set."):
        p = doc.add_paragraph(txt)
        for r in p.runs:
            r.font.name = "Arial"
            r.font.size = Pt(10)

    # Oversized 7.0 inch image with no Figure caption
    img_bytes = _make_sample_png(1200, 600, "Oversized Architecture Image")
    p_img = doc.add_paragraph()
    p_img.add_run().add_picture(io.BytesIO(img_bytes), width=Inches(7.0))

    doc.add_heading("CHAPTER III - SYSTEM DEVELOPMENT", level=1)
    doc.add_heading("3.1 Model Development", level=2)
    p3 = doc.add_paragraph("The methodology ingests CSV sensor streams, normalizes readings, and trains an LSTM network.")
    for r in p3.runs:
        r.font.name = "Calibri"
        r.font.size = Pt(10.5)

    # Intentional missing section 3.4, missing Acknowledgement, missing Abstract, missing TOC
    doc.add_heading("REFERENCES", level=1)
    doc.add_paragraph("[1] Smith J., Smart Energy Forecasting Models, Energy Journal, 2022.")
    doc.add_paragraph("[2] Doe A., Deep Learning for Time Series, IEEE Access, 2023.")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_scanned_image_pdf() -> bytes:
    """Create a genuine scanned image-only PDF (zero text layer) to verify OCR extraction."""
    img = Image.new("RGB", (1200, 1600), color="white")
    draw = ImageDraw.Draw(img)
    try:
        font_lg = ImageFont.truetype("arial.ttf", 44)
        font_md = ImageFont.truetype("arial.ttf", 30)
    except Exception:
        font_lg = ImageFont.load_default()
        font_md = ImageFont.load_default()

    draw.text((120, 120), "CHAPTER I INTRODUCTION", fill="black", font=font_lg)
    draw.text((120, 220), "1.1 Introduction", fill="black", font=font_lg)
    draw.text((120, 320), "This scanned academic project report evaluates deep learning", fill="black", font=font_md)
    draw.text((120, 380), "algorithms for automated medical image diagnosis.", fill="black", font=font_md)
    draw.text((120, 480), "REFERENCES", fill="black", font=font_lg)
    draw.text((120, 560), "[1] Patel R., Medical Imaging with CNNs, IEEE, 2024.", fill="black", font=font_md)

    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")

    pdf = fitz.open()
    page = pdf.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=img_buf.getvalue())
    out = pdf.tobytes()
    pdf.close()
    return out


def _make_source_code_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("src/train_model.py", "import torch\nimport pandas as pd\nimport sklearn\ndef train(): pass\n")
        zf.writestr("src/api_server.py", "from fastapi import FastAPI\napp = FastAPI()\n")
        zf.writestr("README.md", "# Smart Campus Energy Forecaster\nBuilt with Python, PyTorch, and FastAPI.")
    return buf.getvalue()


def test_01_auth_rbac_and_security(client: TestClient):
    # Register Student A
    r_a = client.post("/api/v1/auth/register", json={
        "email": "student_a@csmss.edu.in",
        "full_name": "Aarav Deshmukh",
        "password": "Password@123",
        "prn_number": "2321331245001",
        "roll_number": "AI3301",
    })
    assert r_a.status_code in (201, 409)
    if r_a.status_code == 409:
        r_a = client.post("/api/v1/auth/login", json={"email": "student_a@csmss.edu.in", "password": "Password@123"})
    assert r_a.status_code == 200 or r_a.status_code == 201
    token_a = r_a.json()["access_token"]

    # Register Student B
    r_b = client.post("/api/v1/auth/register", json={
        "email": "student_b@csmss.edu.in",
        "full_name": "Sneha Patil",
        "password": "Password@123",
        "prn_number": "2321331245002",
        "roll_number": "AI3302",
    })
    assert r_b.status_code in (201, 409)
    if r_b.status_code == 409:
        r_b = client.post("/api/v1/auth/login", json={"email": "student_b@csmss.edu.in", "password": "Password@123"})
    token_b = r_b.json()["access_token"]

    # Student must be blocked from Admin panel
    r_adm_block = client.get("/api/v1/admin/stats", headers=_auth_header(token_a))
    assert r_adm_block.status_code == 403

    # Admin login succeeds & masks secrets
    r_adm = client.post("/api/v1/auth/login", json={
        "email": settings.DEFAULT_ADMIN_EMAIL,
        "password": settings.DEFAULT_ADMIN_PASSWORD,
    })
    assert r_adm.status_code == 200
    admin_token = r_adm.json()["access_token"]
    r_stats = client.get("/api/v1/admin/stats", headers=_auth_header(admin_token))
    assert r_stats.status_code == 200
    assert r_stats.json()["templates_total"] >= 1

    # Create a report owned by Student A; verify Student B cannot access it
    rep = client.post("/api/v1/reports", headers=_auth_header(token_a), json={
        "title": "Private Isolation Check Project",
        "short_description": "Testing strict student isolation.",
    })
    assert rep.status_code == 201
    rid = rep.json()["id"]

    r_b_get = client.get(f"/api/v1/reports/{rid}", headers=_auth_header(token_b))
    assert r_b_get.status_code == 403

    # Malware/bad-header rejection check (MZ binary disguised as PDF)
    bad_up = client.post(
        "/api/v1/analyzer/upload",
        headers=_auth_header(token_a),
        files={"file": ("evil.pdf", b"MZ\x90\x00fake-exe-payload", "application/pdf")},
    )
    assert bad_up.status_code == 400

    # Clean up temporary report
    assert client.delete(f"/api/v1/reports/{rid}", headers=_auth_header(token_a)).status_code == 200


def test_02_mode_a_complete_workflow_and_exports(client: TestClient):
    r_login = client.post("/api/v1/auth/login", json={"email": "student_a@csmss.edu.in", "password": "Password@123"})
    token = r_login.json()["access_token"]
    hdr = _auth_header(token)

    # 1. Create group project with 3 members & faculty
    create_res = client.post("/api/v1/reports", headers=hdr, json={
        "title": "AI-Driven Smart Campus Energy Forecasting Platform",
        "short_description": "A deep learning and FastAPI web platform that predicts hourly campus electrical demand using historical sensor telemetry and weather data.",
        "domain": "Artificial Intelligence and Data Science",
        "problem_statement": "Manual electricity load scheduling causes peak demand penalties and energy waste across college campuses.",
        "objectives_json": [
            "Design an automated telemetry ingestion and preprocessing pipeline.",
            "Implement LSTM and Gradient Boosted models for hourly load forecasting.",
            "Evaluate model accuracy using MAE, RMSE, and R-squared metrics.",
            "Deliver a real-time web dashboard for campus energy engineers.",
        ],
        "proposed_solution": "Combine time-series feature engineering, LSTM neural networks, and a FastAPI/React analytics dashboard.",
        "report_type": "btech_mini_project",
        "academic_year": "2026 – 2027",
        "reference_style": "IEEE",
        "students": [
            {"order_index": 0, "salutation": "Mr.", "full_name": "Aarav Deshmukh", "prn_number": "2321331245001", "roll_number": "AI3301"},
            {"order_index": 1, "salutation": "Ms.", "full_name": "Diya Kulkarni", "prn_number": "2321331245002", "roll_number": "AI3302"},
            {"order_index": 2, "salutation": "Mr.", "full_name": "Omkar Joshi", "prn_number": "2321331245003", "roll_number": "AI3303"},
        ],
        "faculty_info": {
            "guide_name": "Prof. S. V. Shinde",
            "coordinator_name": "Dr. V. S. Karwande",
            "hod_name": "Dr. S. R. Zanwar",
            "principal_name": "Dr. G. B. Dongre",
        },
    })
    assert create_res.status_code == 201
    rid = create_res.json()["id"]
    assert len(create_res.json()["students"]) == 3

    # 2. Upload supporting Source Code ZIP and CSV Dataset
    up_zip = client.post(
        f"/api/v1/reports/{rid}/files",
        headers=hdr,
        data={"category": "source_code"},
        files={"file": ("campus_energy_src.zip", _make_source_code_zip(), "application/zip")},
    )
    assert up_zip.status_code == 200
    assert "Python" in up_zip.json()["extracted_summary_json"]["languages"]
    assert "fastapi" in up_zip.json()["extracted_summary_json"]["libraries"]

    csv_data = b"timestamp,temp_c,humidity,occupancy,load_kw\n2026-01-01 08:00,24.5,58,420,182.4\n2026-01-01 09:00,26.1,54,680,245.9\n"
    up_csv = client.post(
        f"/api/v1/reports/{rid}/files",
        headers=hdr,
        data={"category": "dataset"},
        files={"file": ("campus_load_sample.csv", csv_data, "text/csv")},
    )
    assert up_csv.status_code == 200
    assert up_csv.json()["extracted_summary_json"]["dataset_info"]["column_count"] == 5

    # 3. Generate & Confirm Project Understanding (Mode A Step 5)
    und = client.post(f"/api/v1/reports/{rid}/understanding", headers=hdr)
    assert und.status_code == 200
    u_json = und.json()["understanding_json"]
    assert u_json["dataset_info"]["verified"] is True
    assert len(u_json["objectives"]) >= 4

    conf = client.put(f"/api/v1/reports/{rid}/understanding", headers=hdr, json={
        "understanding_json": u_json,
        "confirmed": True,
    })
    assert conf.status_code == 200 and conf.json()["confirmed"] is True

    # 4. Generate Complete Report (Mode A Step 6)
    gen = client.post(f"/api/v1/reports/{rid}/generate?sync=true", headers=hdr)
    assert gen.status_code == 200
    rep_full = gen.json()["report"]
    assert len(rep_full["sections"]) >= 20
    assert len(rep_full["diagrams"]) >= 4

    # 5. Edit a single section, regenerate another section, check Revision History
    sec0 = rep_full["sections"][0]
    edit_r = client.put(f"/api/v1/reports/{rid}/sections/{sec0['id']}", headers=hdr, json={
        "content_markdown": sec0["content_markdown"] + "\n\nAdditional verified engineering context added by student in editor.",
    })
    assert edit_r.status_code == 200

    sec1 = rep_full["sections"][1]
    regen_r = client.post(f"/api/v1/reports/{rid}/sections/{sec1['id']}/regenerate", headers=hdr, json={
        "instructions": "Keep measurable action verbs",
        "preserve_tables": True,
    })
    assert regen_r.status_code == 200

    # Verify edit to sec0 was NOT overwritten when sec1 was regenerated!
    rep_after = client.get(f"/api/v1/reports/{rid}", headers=hdr).json()
    sec0_after = next(s for s in rep_after["sections"] if s["id"] == sec0["id"])
    assert "Additional verified engineering context" in sec0_after["content_markdown"]

    revs = client.get(f"/api/v1/reports/{rid}/revisions", headers=hdr).json()
    assert len(revs) >= 3

    # 6. Generate extra UML diagrams & upload custom large figure (verifying width cap <= 5.5 in)
    d_seq = client.post(f"/api/v1/diagrams/reports/{rid}", headers=hdr, json={
        "chapter_number": 3,
        "section_number": "3.2",
        "diagram_type": "sequence",
        "title": "Forecasting API Request Sequence",
    })
    assert d_seq.status_code == 201
    d_up = client.post(
        f"/api/v1/diagrams/reports/{rid}/upload",
        headers=hdr,
        data={"title": "Campus Dashboard Screenshot", "chapter_number": "4", "section_number": "4.3", "width_in": "8.0"},
        files={"file": ("dashboard.png", _make_sample_png(1600, 900, "Dashboard UI"), "image/png")},
    )
    assert d_up.status_code == 201
    assert d_up.json()["width_in"] <= 5.5

    # 7. Run Complete 19-Point Validation Engine (including mandatory >= 40-page check)
    val = client.post(f"/api/v1/exports/reports/{rid}/validate", headers=hdr)
    assert val.status_code == 200
    val_json = val.json()
    assert val_json["summary"]["total_checks"] >= 18
    assert val_json["summary"]["page_count"] >= 40
    # Mandatory front pages, chapters, students, faculty, formatting, index, images, min_page_count must PASS
    check_map = {c["id"]: c["status"] for c in val_json["checks"]}
    assert check_map["min_page_count"] == "PASS"
    assert check_map["front_pages"] == "PASS"
    assert check_map["mandatory_chapters"] == "PASS"
    assert check_map["student_info"] == "PASS"
    assert check_map["college_faculty_info"] == "PASS"
    assert check_map["toc_index_updated"] == "PASS"
    assert check_map["page_numbering_accuracy"] == "PASS"
    assert check_map["broken_images"] == "PASS"
    assert check_map["pdf_layout_integrity"] == "PASS"

    # 8. Export Editable DOCX & inspect exact OOXML formatting!
    docx_res = client.post(f"/api/v1/exports/reports/{rid}/download/docx", headers=hdr)
    assert docx_res.status_code == 200
    doc = Document(io.BytesIO(docx_res.content))
    assert len(doc.sections) == 3  # Unnumbered cover/certs, Roman front matter, Arabic chapters
    assert abs(doc.sections[2].page_width.inches - 8.27) < 0.05
    assert abs(doc.sections[2].left_margin.inches - 1.5) < 0.05
    assert abs(doc.sections[2].right_margin.inches - 1.0) < 0.05
    full_docx_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Aarav Deshmukh" in full_docx_text
    assert "Diya Kulkarni" in full_docx_text
    assert "Omkar Joshi" in full_docx_text
    assert "THESIS APPROVAL CERTIFICATE" in full_docx_text
    assert "CHAPTER I – INTRODUCTION" in full_docx_text
    assert "CHAPTER V – CONCLUSION AND FUTURE SCOPE" in full_docx_text
    assert "TABLE OF CONTENTS" in full_docx_text

    # 9. Export Rendered PDF & verify via PyMuPDF!
    pdf_res = client.post(f"/api/v1/exports/reports/{rid}/download/pdf", headers=hdr)
    assert pdf_res.status_code == 200
    pdf_doc = fitz.open(stream=pdf_res.content, filetype="pdf")
    assert len(pdf_doc) >= 10
    # Verify A4 page dimensions (~595 x 842 pt)
    assert abs(pdf_doc[0].rect.width - 595.28) < 3.0
    assert abs(pdf_doc[0].rect.height - 841.89) < 3.0
    all_pdf_text = "\n".join(pdf_doc[i].get_text("text") for i in range(len(pdf_doc)))
    assert "CHAPTER I" in all_pdf_text
    assert "TABLE OF CONTENTS" in all_pdf_text
    assert "Aarav Deshmukh" in all_pdf_text
    pdf_doc.close()

    # 10. Export Reference List & Full Archive ZIP
    ref_res = client.post(f"/api/v1/exports/reports/{rid}/download/references", headers=hdr)
    assert ref_res.status_code == 200
    zip_res = client.post(f"/api/v1/exports/reports/{rid}/download/archive", headers=hdr)
    assert zip_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
        names = zf.namelist()
        assert any(n.endswith(".docx") for n in names)
        assert any(n.endswith(".pdf") for n in names)
        assert "validation_summary.json" in names
        assert "references.txt" in names


def test_03_mode_b_bad_docx_analysis_correction_and_diff_revert(client: TestClient):
    r_login = client.post("/api/v1/auth/login", json={"email": "student_a@csmss.edu.in", "password": "Password@123"})
    hdr = _auth_header(r_login.json()["access_token"])

    orig_bytes = _make_badly_formatted_docx()
    up = client.post(
        "/api/v1/analyzer/upload",
        headers=hdr,
        data={"title": "Campus Energy Forecasting Report", "guide_name": "Prof. K. M. Patil", "sync": "true"},
        files={"file": ("broken_student_report.docx", orig_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert up.status_code == 201
    rid = up.json()["report_id"]

    # Preserved original file MUST match uploaded bytes identically!
    orig_dl = client.get(f"/api/v1/analyzer/{rid}/original-file", headers=hdr)
    assert orig_dl.status_code == 200
    assert orig_dl.content == orig_bytes

    # Inspect real computed compliance scores & findings
    an = client.get(f"/api/v1/analyzer/{rid}/analysis", headers=hdr).json()
    assert an["scores"]["formatting"] < 70
    assert an["scores"]["structure"] < 60
    rule_ids = {f["rule_id"] for f in an["findings"]}
    assert "wrong_page_size" in rule_ids
    assert "wrong_left_margin" in rule_ids
    assert "wrong_font" in rule_ids
    assert "missing_acknowledgement" in rule_ids
    assert "missing_section_3.4" in rule_ids
    assert "first_person_pronouns" in rule_ids
    assert "duplicate_paragraphs" in rule_ids
    assert "oversized_images" in rule_ids
    assert "missing_doi" in rule_ids

    # Mode B Level 1 (Formatting Only) — strictly preserves original student benchmark string!
    c1 = client.post(f"/api/v1/analyzer/{rid}/correct?sync=true", headers=hdr, json={
        "correction_level": "formatting_only",
        "preserve_original_content": True,
    })
    assert c1.status_code == 200
    rep1 = client.get(f"/api/v1/reports/{rid}", headers=hdr).json()
    joined1 = "\n".join(s["content_markdown"] for s in rep1["sections"])
    assert "93.4% accuracy on the campus test set" in joined1

    # Mode B Level 3 (Complete Improvement) — produces reviewable before/after changes!
    c3 = client.post(f"/api/v1/analyzer/{rid}/correct?sync=true", headers=hdr, json={
        "correction_level": "complete",
        "preserve_original_content": True,
    })
    assert c3.status_code == 200
    changes = c3.json()["changes"]
    assert len(changes) >= 1

    # Test Rejecting ("Keep Original") on a modified section restores exact original text!
    mod_change = next((c for c in changes if c["change_type"] == "modified" and c["section_number"] == "1.1"), None)
    assert mod_change is not None
    dec = client.post(f"/api/v1/analyzer/{rid}/changes/decide", headers=hdr, json={
        "decisions": {mod_change["id"]: "rejected"},
    })
    assert dec.status_code == 200 and dec.json()["reverted"] == 1
    rep_rev = client.get(f"/api/v1/reports/{rid}", headers=hdr).json()
    sec11 = next(s for s in rep_rev["sections"] if s["section_number"] == "1.1")
    assert sec11["content_markdown"] == mod_change["original_text"]

    # Export corrected DOCX, PDF, Analysis Summary PDF, and Archive ZIP (preserving original!)
    assert client.post(f"/api/v1/exports/reports/{rid}/download/docx", headers=hdr).status_code == 200
    assert client.post(f"/api/v1/exports/reports/{rid}/download/pdf", headers=hdr).status_code == 200
    an_pdf = client.post(f"/api/v1/exports/reports/{rid}/download/analysis-pdf", headers=hdr)
    assert an_pdf.status_code == 200 and an_pdf.content.startswith(b"%PDF-")

    arch = client.post(f"/api/v1/exports/reports/{rid}/download/archive", headers=hdr)
    assert arch.status_code == 200
    with zipfile.ZipFile(io.BytesIO(arch.content)) as zf:
        assert "original_preserved/broken_student_report.docx" in zf.namelist()
        assert "corrections_performed.json" in zf.namelist()


def test_04_mode_b_scanned_pdf_ocr(client: TestClient):
    r_login = client.post("/api/v1/auth/login", json={"email": "student_a@csmss.edu.in", "password": "Password@123"})
    hdr = _auth_header(r_login.json()["access_token"])

    scanned_pdf = _make_scanned_image_pdf()
    up = client.post(
        "/api/v1/analyzer/upload",
        headers=hdr,
        data={"title": "Scanned Medical Imaging Report", "sync": "true"},
        files={"file": ("scanned_report.pdf", scanned_pdf, "application/pdf")},
    )
    assert up.status_code == 201
    rid = up.json()["report_id"]

    an = client.get(f"/api/v1/analyzer/{rid}/analysis", headers=hdr).json()
    assert an["ocr_used"] is True
    assert an["extraction_method"] == "ocr"
    assert "CHAPTER" in an["original_text_preview"].upper() or "MEDICAL" in an["original_text_preview"].upper()


def test_05_admin_template_versioning_and_concurrency(client: TestClient):
    r_adm = client.post("/api/v1/auth/login", json={
        "email": settings.DEFAULT_ADMIN_EMAIL,
        "password": settings.DEFAULT_ADMIN_PASSWORD,
    })
    adm_hdr = _auth_header(r_adm.json()["access_token"])

    r_stu_a = client.post("/api/v1/auth/login", json={"email": "student_a@csmss.edu.in", "password": "Password@123"})
    r_stu_b = client.post("/api/v1/auth/login", json={"email": "student_b@csmss.edu.in", "password": "Password@123"})
    hdr_a = _auth_header(r_stu_a.json()["access_token"])
    hdr_b = _auth_header(r_stu_b.json()["access_token"])

    # Create a report on v1.0.0 BEFORE admin publishes v1.1.0
    old_rep = client.post("/api/v1/reports", headers=hdr_a, json={"title": "Pinned Template Test Report"}).json()
    old_tpl_id = old_rep["template_version_id"]

    # Admin clones & publishes v1.1.0 as default
    active = client.get("/api/v1/templates/active", headers=adm_hdr).json()
    new_tpl = client.post("/api/v1/templates", headers=adm_hdr, json={
        "template_code": active["template_code"],
        "name": "CSMSS DBATU Template v1.1.0",
        "version": "1.1.0",
        "status": "draft",
        "config_json": active["config_json"],
    }).json()
    pub = client.post(f"/api/v1/templates/{new_tpl['id']}/publish?set_as_default=true", headers=adm_hdr)
    assert pub.status_code == 200 and pub.json()["is_default"] is True

    # Old report MUST retain its original template_version_id!
    old_check = client.get(f"/api/v1/reports/{old_rep['id']}", headers=hdr_a).json()
    assert old_check["template_version_id"] == old_tpl_id

    # Explicit opt-in upgrade switches report to v1.1.0
    upg = client.post(f"/api/v1/reports/{old_rep['id']}/upgrade-template", headers=hdr_a)
    assert upg.status_code == 200 and upg.json()["template_version_id"] == new_tpl["id"]

    # Restore v1.0.0 as default cleanly
    client.post(f"/api/v1/templates/{old_tpl_id}/publish?set_as_default=true", headers=adm_hdr)

    # Concurrent multi-user requests
    def _create_and_fetch(hdr_u, idx):
        r = client.post("/api/v1/reports", headers=hdr_u, json={"title": f"Concurrent Student Report {idx}"})
        assert r.status_code == 201
        d = client.get("/api/v1/reports/dashboard/overview", headers=hdr_u)
        assert d.status_code == 200
        return r.json()["id"]

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [
            ex.submit(_create_and_fetch, hdr_a, 1),
            ex.submit(_create_and_fetch, hdr_b, 2),
            ex.submit(_create_and_fetch, hdr_a, 3),
            ex.submit(_create_and_fetch, hdr_b, 4),
        ]
        ids = [f.result() for f in futs]
        assert len(set(ids)) == 4

    # Test permanent data deletion on Student B
    del_b = client.delete("/api/v1/auth/me", headers=hdr_b)
    assert del_b.status_code == 200
    assert client.get("/api/v1/auth/me", headers=hdr_b).status_code == 401


def test_06_strict_min_page_fail_and_secret_redaction(client: TestClient):
    """Verify < min_pages triggers mandatory FAIL and uploaded secrets are stripped from Appendix I & ZIP."""
    r_login = client.post("/api/v1/auth/login", json={"email": "student_a@csmss.edu.in", "password": "Password@123"})
    hdr = _auth_header(r_login.json()["access_token"])

    # Create a standard (short) report with strict min_pages=40 forced AFTER generation
    rep = client.post("/api/v1/reports", headers=hdr, json={
        "title": "Short Report Strict Minimum Validation Test",
        "short_description": "Testing mandatory failure below 40 pages and secret redaction.",
        "generation_options": {
            "report_length": "standard",
            "min_pages": 15,
            "target_pages": 20,
            "technical_detail": "basic",
            "enable_diagrams": False,
            "enable_research": False,
            "include_source_code_appendix": True,
            "include_separate_title_page": False,
        },
        "students": [{"order_index": 0, "salutation": "Mr.", "full_name": "Aarav Deshmukh", "prn_number": "2321331245001"}],
        "faculty_info": {"guide_name": "Dr. V. S. Karwande"},
    }).json()
    rid = rep["id"]

    # Upload a ZIP with both a real module containing a secret assignment AND a .env file
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr(".env", "SERPAPI_API_KEY=super_secret_should_never_appear_999999\n")
        zf.writestr("config.py", 'API_KEY = "sk-live-secret9876543210abcdef123456"\nROUTES = ["DEL-BOM"]\n')
    up = client.post(
        f"/api/v1/reports/{rid}/files",
        headers=hdr,
        data={"category": "source_code"},
        files={"file": ("secret_test.zip", zbuf.getvalue(), "application/zip")},
    )
    assert up.status_code == 200
    sf = client.get(f"/api/v1/reports/{rid}/source-files", headers=hdr).json()
    paths = [x["path"] for x in sf["files"]]
    assert ".env" not in paths
    assert "config.py" in paths

    # Download supplementary source-code ZIP and confirm zero leaked secrets!
    sc_zip = client.post(f"/api/v1/exports/reports/{rid}/download/source-code", headers=hdr)
    assert sc_zip.status_code == 200
    with zipfile.ZipFile(io.BytesIO(sc_zip.content)) as zf:
        cfg_txt = zf.read("config.py").decode("utf-8")
        assert "sk-live-secret9876543210abcdef123456" not in cfg_txt
        assert "REDACTED" in cfg_txt

    # Generate short standard report (~14-18 pages) then enforce min_pages=40 and verify mandatory FAIL!
    gen = client.post(f"/api/v1/reports/{rid}/generate?sync=true", headers=hdr)
    assert gen.status_code == 200
    client.put(f"/api/v1/reports/{rid}", headers=hdr, json={
        "generation_options_json": {**rep["generation_options_json"], "min_pages": 40}
    })
    val = client.post(f"/api/v1/exports/reports/{rid}/validate", headers=hdr).json()
    cmap = {c["id"]: c for c in val["checks"]}
    assert val["summary"]["page_count"] < 40
    assert cmap["min_page_count"]["status"] == "FAIL"
    assert cmap["min_page_count"]["mandatory"] is True
    assert val["overall_status"] == "FAIL"

    # Clean up
    assert client.delete(f"/api/v1/reports/{rid}", headers=hdr).status_code == 200
