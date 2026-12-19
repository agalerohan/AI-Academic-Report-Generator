import copy
import re
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from app.models.models import (
    Report,
    ReportDiagram,
    ReportReference,
    ReportRevision,
    ReportSection,
    UploadedFile,
)
from app.services.diagram_service import build_diagram_spec_and_mermaid, render_diagram_to_png_and_svg
from app.services.llm_service import LLMService
from app.services.research_service import format_all_styles, search_academic_literature


def _collect_uploaded_evidence(db: Session, report_id: str) -> dict[str, Any]:
    files = db.query(UploadedFile).filter(UploadedFile.report_id == report_id).all()
    languages: set[str] = set()
    libraries: set[str] = set()
    modules: list[str] = []
    datasets: list[dict[str, Any]] = []
    excerpts: list[str] = []
    screenshots: list[dict[str, Any]] = []

    for f in files:
        s = f.extracted_summary_json or {}
        languages.update(s.get("languages") or [])
        libraries.update(s.get("libraries") or [])
        for m in s.get("modules") or []:
            if m not in modules:
                modules.append(m)
        if s.get("dataset_info"):
            datasets.append({"filename": f.original_filename, **s["dataset_info"]})
        if s.get("text_excerpt"):
            excerpts.append(f"[{f.original_filename}]: {s['text_excerpt'][:700]}")
        if f.category in {"screenshot", "diagram"}:
            screenshots.append({"id": f.id, "filename": f.original_filename, "stored_path": f.stored_path, "category": f.category})

    return {
        "file_count": len(files),
        "languages": sorted(languages),
        "libraries": sorted(libraries),
        "modules": modules[:18],
        "datasets": datasets,
        "excerpts": excerpts[:5],
        "screenshots": screenshots,
    }


def generate_project_understanding(db: Session, report: Report) -> dict[str, Any]:
    """
    Mode A Step 5: Build a structured project understanding document from student inputs
    and inspected supporting project files, identifying missing details for confirmation.
    """
    evidence = _collect_uploaded_evidence(db, report.id)
    llm = LLMService(db)

    if llm.is_live_llm_available():
        sys_prompt = (
            "You are a senior academic project advisor for B.Tech/M.Tech AI & Data Science engineering reports. "
            "Produce a factual, strictly grounded JSON project understanding object. Never fabricate experimental numbers, "
            "fake datasets, or fake implementation claims. If something is missing, explicitly list it under missing_details_questions."
        )
        user_prompt = (
            f"Project Title: {report.title}\n"
            f"Domain: {report.domain}\n"
            f"Description: {report.short_description}\n"
            f"Problem Statement: {report.problem_statement}\n"
            f"Objectives: {report.objectives_json}\n"
            f"Proposed Solution: {report.proposed_solution}\n"
            f"Uploaded Files Evidence: {evidence}\n\n"
            "Return JSON with keys: project_overview, problem_statement, objectives (list of 4-6 strings), "
            "proposed_system, technologies (list of strings), algorithms (list of {name, role, justification}), "
            "modules (list of {name, description}), dataset_info ({name, source, size, features, target, split_strategy, verified}), "
            "expected_output, actual_implementation_status, missing_details_questions (list of strings)."
        )
        ai_res = llm.generate_json(sys_prompt, user_prompt, temperature=0.25, max_tokens=2000)
        if ai_res and ai_res.get("project_overview"):
            ai_res["evidence_summary"] = {
                "uploaded_files": evidence["file_count"],
                "detected_languages": evidence["languages"],
                "detected_libraries": evidence["libraries"],
            }
            return ai_res

    # Project-grounded deterministic synthesis when external LLM key is not configured
    desc = (report.short_description or "").strip()
    prob = (report.problem_statement or "").strip()
    sol = (report.proposed_solution or "").strip()
    title = report.title.strip()
    domain = report.domain.strip() or "Artificial Intelligence and Data Science"

    combined_text = f"{title} {desc} {prob} {sol} {' '.join(evidence['libraries'])}".lower()

    # Infer authentic technology stack from uploaded files + description keywords
    techs: list[str] = list(evidence["languages"]) + [lib.title() if lib.islower() else lib for lib in evidence["libraries"]]
    keyword_tech = [
        ("python", "Python 3.x"), ("react", "React"), ("fastapi", "FastAPI"), ("flask", "Flask"),
        ("django", "Django"), ("pytorch", "PyTorch"), ("tensorflow", "TensorFlow"), ("keras", "Keras"),
        ("scikit", "Scikit-learn"), ("xgboost", "XGBoost"), ("opencv", "OpenCV"), ("yolo", "YOLO"),
        ("postgres", "PostgreSQL"), ("sql", "SQL Database"), ("nlp", "NLP / Transformers"), ("cnn", "Convolutional Neural Networks"),
    ]
    for kw, label in keyword_tech:
        if kw in combined_text and all(label.lower() not in t.lower() for t in techs):
            techs.append(label)
    if not techs:
        techs = ["Python 3.x", "Scikit-learn / Pandas / NumPy", "REST API Backend", "Web Frontend"]

    # Infer algorithms grounded in project description
    algos: list[dict[str, str]] = []
    algo_patterns = [
        ("cnn|convolutional|resnet|vgg|mobilenet|image|vision|disease|detection", "Convolutional Neural Network (CNN)", "Automated spatial feature extraction and visual pattern classification", "Captures hierarchical visual features directly from image inputs without manual feature engineering"),
        ("yolo|object detection|bounding box", "YOLO Object Detection Architecture", "Real-time single-stage localization and classification", "Balances inference speed with high mean Average Precision (mAP)"),
        ("transformer|bert|llm|gpt|nlp|sentiment|text|summarize", "Transformer / Attention-Based Model", "Contextual representation learning over sequential text data", "Models long-range dependencies effectively via multi-head self-attention"),
        ("random forest|xgboost|gradient boost|lightgbm|decision tree|tabular|forecast|predict|price|risk", "Gradient Boosted Trees / Random Forest", "Non-linear supervised prediction on structured tabular features", "Handles mixed feature scales, non-linear interactions, and provides feature importance"),
        ("lstm|rnn|time series|gru|arima|forecast", "LSTM / Time-Series Forecasting Model", "Temporal dependency modeling across sequential observations", "Mitigates vanishing gradients to preserve long-term sequential patterns"),
        ("k-means|cluster|anomaly|isolation forest|dbscan", "Unsupervised Clustering / Anomaly Detection", "Pattern discovery and outlier identification without labeled anomalies", "Detects structural deviations and natural groupings in high-dimensional data"),
    ]
    for pat, name, role, just in algo_patterns:
        if re.search(pat, combined_text):
            algos.append({"name": name, "role": role, "justification": just})
    if not algos:
        algos = [
            {
                "name": "Supervised Learning / Analytical Pipeline",
                "role": f"Core decision and modeling engine for {title}",
                "justification": "Provides reproducible, quantifiable performance benchmarked against baseline methods",
            },
            {
                "name": "Feature Normalization & Cross-Validation",
                "role": "Input standardization and leak-free generalization assessment",
                "justification": "Ensures fair comparison across models and reduces overfitting variance",
            },
        ]

    # Build module list from uploaded source modules or project scope
    if evidence["modules"]:
        modules = [
            {"name": f"{m} Module", "description": f"Source implementation component identified from uploaded artifact '{m}'."}
            for m in evidence["modules"][:6]
        ]
    else:
        modules = [
            {"name": "Data Ingestion & Validation Module", "description": f"Collects, validates, and structures input records for {title}."},
            {"name": "Preprocessing & Feature Engineering Module", "description": "Cleans raw inputs, handles missing/noisy values, and prepares standardized model features."},
            {"name": "Core Modeling & Inference Engine", "description": f"Executes {algos[0]['name']} to generate predictions, classifications, or structured analytical outputs."},
            {"name": "Evaluation & Comparative Analysis Module", "description": "Computes standardized quantitative metrics and compares results against baseline methods."},
            {"name": "User Interface & Reporting Module", "description": "Presents actionable outputs, visual analytics, and structured documentation to end users."},
        ]

    # Dataset info strictly from uploaded CSVs or explicitly flagged for user confirmation
    if evidence["datasets"]:
        d0 = evidence["datasets"][0]
        dataset_info = {
            "name": d0.get("filename", "Uploaded Project Dataset"),
            "source": f"Uploaded project file ({d0.get('filename')})",
            "size": f"{d0.get('approx_rows', 'Unknown')} records × {d0.get('column_count', 0)} columns",
            "features": ", ".join(d0.get("columns", [])[:15]),
            "target": d0.get("columns", ["Target Variable"])[-1] if d0.get("columns") else "To be confirmed by student",
            "split_strategy": "70% Training / 15% Validation / 15% Testing (stratified / chronological as applicable)",
            "verified": True,
        }
    else:
        dataset_info = {
            "name": f"{title} Domain Dataset (Confirm source & record count)",
            "source": "Pending student confirmation (upload dataset sample or specify benchmark dataset)",
            "size": "Pending student confirmation",
            "features": "Domain-specific input attributes corresponding to the problem statement",
            "target": "Primary prediction/classification outcome defined by project scope",
            "split_strategy": "70% Training / 15% Validation / 15% Testing",
            "verified": False,
        }

    objectives = [o.strip() for o in (report.objectives_json or []) if str(o).strip()]
    if len(objectives) < 4:
        objectives = [
            f"Analyze existing research methodologies and identify key technical gaps relevant to {title}.",
            f"Design a modular, scalable system architecture tailored for {domain} requirements.",
            f"Implement and integrate core data preprocessing and {algos[0]['name']} pipelines.",
            "Evaluate system performance using rigorous quantitative metrics and compare against baseline approaches.",
            "Deliver a usable, reproducible implementation with comprehensive technical documentation.",
        ]

    missing_questions: list[str] = []
    if not evidence["datasets"]:
        missing_questions.append("Specify the exact dataset source, total sample count, and feature list used in your implementation.")
    if not evidence["file_count"]:
        missing_questions.append("Optionally upload source code ZIP, PPT, or screenshots so the report reflects your exact implementation modules.")
    if not prob:
        missing_questions.append("Confirm or refine the formal problem statement before full chapter generation.")
    missing_questions.append("Provide actual observed experimental metrics (e.g., Accuracy, Precision, Recall, F1, RMSE, or latency) once evaluated so Chapter IV reports verified measurements instead of placeholders.")

    return {
        "project_overview": desc or f"{title} is an academic engineering project in the domain of {domain} focused on building a structured, data-driven software/AI solution.",
        "problem_statement": prob or f"Existing workflows in {domain} related to {title} suffer from manual bottlenecks, inconsistent accuracy, and limited scalability, necessitating an automated and systematically evaluated solution.",
        "objectives": objectives,
        "proposed_system": sol or f"The proposed system for {title} integrates structured preprocessing, {algos[0]['name']}, modular API/application layers, and quantitative evaluation to deliver reliable, interpretable outputs.",
        "technologies": techs,
        "algorithms": algos,
        "modules": modules,
        "dataset_info": dataset_info,
        "expected_output": f"A verified, end-to-end working prototype of {title} producing reproducible analytical predictions/outputs accompanied by quantitative evaluation tables and visual comparisons.",
        "actual_implementation_status": (
            f"Inspected {evidence['file_count']} uploaded supporting file(s); detected languages: {', '.join(evidence['languages']) or 'not yet uploaded'}, libraries: {', '.join(evidence['libraries'][:8]) or 'none detected'}."
            if evidence["file_count"]
            else "No supporting code/dataset files uploaded yet — report structure will document proposed design and mark experimental metrics clearly for verification."
        ),
        "experimental_results": [],
        "missing_details_questions": missing_questions,
        "evidence_summary": {
            "uploaded_files": evidence["file_count"],
            "detected_languages": evidence["languages"],
            "detected_libraries": evidence["libraries"],
        },
    }


def _strip_first_person(text: str) -> str:
    """Enforce college formatting rule: avoid first-person pronouns (I, we, our) in chapters."""
    replacements = [
        (r"\bWe have developed\b", "This work presents"),
        (r"\bwe have developed\b", "this work presents"),
        (r"\bWe propose\b", "This study proposes"),
        (r"\bwe propose\b", "this study proposes"),
        (r"\bOur proposed\b", "The proposed"),
        (r"\bour proposed\b", "the proposed"),
        (r"\bOur system\b", "The proposed system"),
        (r"\bour system\b", "the proposed system"),
        (r"\bOur model\b", "The proposed model"),
        (r"\bour model\b", "the proposed model"),
        (r"\bWe use\b", "The system utilizes"),
        (r"\bwe use\b", "the system utilizes"),
        (r"\bWe evaluate\b", "The study evaluates"),
        (r"\bwe evaluate\b", "the study evaluates"),
    ]
    out = text
    for pat, rep in replacements:
        out = re.sub(pat, rep, out)
    return out


def _extract_abbreviations(text: str, extra_techs: list[str]) -> list[dict[str, str]]:
    known = {
        "AI": "Artificial Intelligence",
        "ML": "Machine Learning",
        "DL": "Deep Learning",
        "CNN": "Convolutional Neural Network",
        "RNN": "Recurrent Neural Network",
        "LSTM": "Long Short-Term Memory",
        "NLP": "Natural Language Processing",
        "API": "Application Programming Interface",
        "REST": "Representational State Transfer",
        "EDA": "Exploratory Data Analysis",
        "RMSE": "Root Mean Square Error",
        "MAE": "Mean Absolute Error",
        "AUC": "Area Under the ROC Curve",
        "ROC": "Receiver Operating Characteristic",
        "DOI": "Digital Object Identifier",
        "IEEE": "Institute of Electrical and Electronics Engineers",
        "DBATU": "Dr. Babasaheb Ambedkar Technological University",
        "CSMSS": "Chhatrapati Shahu Maharaj Shikshan Sanstha",
        "SQL": "Structured Query Language",
        "UI": "User Interface",
        "UX": "User Experience",
        "PDF": "Portable Document Format",
        "DOCX": "Office Open XML Document",
        "OCR": "Optical Character Recognition",
        "DFD": "Data Flow Diagram",
        "UML": "Unified Modeling Language",
        "JSON": "JavaScript Object Notation",
        "GPU": "Graphics Processing Unit",
        "CPU": "Central Processing Unit",
        "RAM": "Random Access Memory",
        "SVM": "Support Vector Machine",
        "XGBoost": "Extreme Gradient Boosting",
        "YOLO": "You Only Look Once",
    }
    blob = text + " " + " ".join(extra_techs)
    found = []
    for abbr, full in sorted(known.items()):
        if re.search(rf"\b{re.escape(abbr)}\b", blob):
            found.append({"symbol": abbr, "illustration": full})
    return found[:25]


def create_revision_snapshot(db: Session, report: Report, summary: str, user_id: Optional[str] = None) -> ReportRevision:
    sections = (
        db.query(ReportSection)
        .filter(ReportSection.report_id == report.id)
        .order_by(ReportSection.order_index)
        .all()
    )
    diagrams = (
        db.query(ReportDiagram)
        .filter(ReportDiagram.report_id == report.id)
        .order_by(ReportDiagram.order_index)
        .all()
    )
    refs = (
        db.query(ReportReference)
        .filter(ReportReference.report_id == report.id)
        .order_by(ReportReference.citation_key)
        .all()
    )
    snapshot = {
        "title": report.title,
        "front_matter_json": copy.deepcopy(report.front_matter_json or {}),
        "appendices_json": copy.deepcopy(report.appendices_json or []),
        "sections": [
            {
                "id": s.id,
                "chapter_number": s.chapter_number,
                "chapter_roman": s.chapter_roman,
                "chapter_title": s.chapter_title,
                "section_number": s.section_number,
                "section_title": s.section_title,
                "level": s.level,
                "order_index": s.order_index,
                "content_markdown": s.content_markdown,
                "tables_json": s.tables_json,
                "equations_json": s.equations_json,
                "page_break_before": s.page_break_before,
            }
            for s in sections
        ],
        "diagrams": [
            {
                "id": d.id,
                "chapter_number": d.chapter_number,
                "section_number": d.section_number,
                "figure_number": d.figure_number,
                "title": d.title,
                "caption": d.caption,
                "mermaid_code": d.mermaid_code,
            }
            for d in diagrams
        ],
        "references_count": len(refs),
    }
    report.current_version_num = (report.current_version_num or 0) + 1
    rev = ReportRevision(
        report_id=report.id,
        version_num=report.current_version_num,
        summary=summary,
        snapshot_json=snapshot,
        created_by_id=user_id or report.owner_id,
    )
    db.add(rev)
    db.commit()
    return rev


def generate_complete_report(
    db: Session,
    report: Report,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """
    Mode A Step 6: Generate a complete college-compliant academic project report
    strictly following the report's pinned TemplateVersion.config_json.
    """
    def step(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    tpl_cfg = report.template_version.config_json
    understanding = report.understanding_json or generate_project_understanding(db, report)
    report.understanding_json = understanding
    report.status = "generating"
    db.commit()

    # Dispatch to 12-stage deep 40+ page academic pipeline when configured for detailed/extended/custom reports
    gen_opts = report.generation_options_json or {}
    report_len = str(gen_opts.get("report_length", "detailed")).lower()
    min_pages = int(gen_opts.get("min_pages", 40 if report_len in {"detailed", "extended", "custom"} else 15))
    if report_len in {"detailed", "extended", "custom"} or min_pages >= 35:
        from app.services.deep_report_pipeline import generate_detailed_40_plus_report
        return generate_detailed_40_plus_report(
            db=db,
            report=report,
            understanding=understanding,
            strip_fp_fn=_strip_first_person,
            extract_abbr_fn=_extract_abbreviations,
            create_rev_fn=create_revision_snapshot,
            progress_cb=progress_cb,
        )

    llm = LLMService(db)
    step(10, "Retrieving genuine academic publications from OpenAlex / Crossref...")

    # 1. Fetch & store real verified references if report has < 5 references
    existing_refs = (
        db.query(ReportReference)
        .filter(ReportReference.report_id == report.id)
        .order_by(ReportReference.citation_key)
        .all()
    )
    if len(existing_refs) < 5:
        query = f"{report.title} {report.domain}".strip()
        papers = search_academic_literature(query, limit=12, year_from=2021)
        if len(papers) < 5:
            papers += search_academic_literature(report.title, limit=8)
        next_key = len(existing_refs) + 1
        seen_titles = {r.title.lower() for r in existing_refs}
        for p in papers:
            if p["title"].lower() in seen_titles:
                continue
            seen_titles.add(p["title"].lower())
            styles = format_all_styles(p, next_key)
            ref = ReportReference(
                report_id=report.id,
                citation_key=next_key,
                authors=p.get("authors", ""),
                title=p.get("title", ""),
                venue=p.get("venue", ""),
                publisher=p.get("publisher", ""),
                year=p.get("year", ""),
                volume=p.get("volume", ""),
                issue=p.get("issue", ""),
                pages=p.get("pages", ""),
                doi=p.get("doi", ""),
                url=p.get("url", ""),
                source_db=p.get("source_db", "openalex"),
                verification_status=p.get("verification_status", "verified"),
                verification_notes=p.get("verification_notes", ""),
                abstract_snippet=p.get("abstract_snippet", ""),
                **styles,
            )
            db.add(ref)
            next_key += 1
        db.commit()
        existing_refs = (
            db.query(ReportReference)
            .filter(ReportReference.report_id == report.id)
            .order_by(ReportReference.citation_key)
            .all()
        )

    step(22, "Generating project-specific technical diagrams...")

    # 2. Generate essential project diagrams if none exist yet
    existing_diags = db.query(ReportDiagram).filter(ReportDiagram.report_id == report.id).all()
    if not existing_diags:
        modules = understanding.get("modules") or []
        techs = understanding.get("technologies") or []
        algos = [a["name"] if isinstance(a, dict) else str(a) for a in (understanding.get("algorithms") or [])]
        ds_info = understanding.get("dataset_info") or {}

        default_diags = [
            (3, "3.1", "3.1", "flowchart", f"Process Flowchart of {report.title}", f"Figure 3.1: Process Flowchart of {report.title}"),
            (3, "3.2", "3.2", "architecture", f"System Architecture of {report.title}", f"Figure 3.2: System Architecture of {report.title}"),
            (3, "3.3", "3.3", "ml_workflow", f"Methodology & Modeling Pipeline", f"Figure 3.3: Methodology and Modeling Pipeline for {report.title}"),
            (3, "3.5", "3.4", "dfd", f"Data Flow Diagram (Level 1)", f"Figure 3.4: Data Flow Diagram (Level 1) of {report.title}"),
        ]
        for idx, (ch, sec_no, fig_no, dtype, dtitle, dcap) in enumerate(default_diags):
            spec, mermaid_code = build_diagram_spec_and_mermaid(
                diagram_type=dtype,
                title=dtitle,
                project_title=report.title,
                modules=modules,
                technologies=techs,
                algorithms=algos,
                dataset_info=ds_info,
            )
            png_path, svg_str = render_diagram_to_png_and_svg(spec, f"reports/{report.id}/diagrams", f"fig_{fig_no.replace('.', '_')}")
            db.add(
                ReportDiagram(
                    report_id=report.id,
                    chapter_number=ch,
                    section_number=sec_no,
                    figure_number=fig_no,
                    diagram_type=dtype,
                    title=dtitle,
                    caption=dcap,
                    mermaid_code=mermaid_code,
                    spec_json=spec,
                    svg_content=svg_str,
                    image_storage_path=png_path,
                    width_in=5.2,
                    order_index=idx,
                )
            )
        db.commit()

    # 3. Build Chapters & Sections strictly from TemplateVersion.config_json
    db.query(ReportSection).filter(ReportSection.report_id == report.id).delete()
    db.commit()

    chapters_cfg = tpl_cfg.get("chapters") or []
    order_idx = 0
    all_generated_text: list[str] = []
    total_chapters = max(1, len(chapters_cfg))

    for ch_idx, ch in enumerate(chapters_cfg):
        ch_num = ch["number"]
        ch_roman = ch["roman"]
        ch_title = ch["title"]
        step(28 + int((ch_idx / total_chapters) * 58), f"Generating Chapter {ch_roman} – {ch_title}...")

        for sec in ch.get("sections", []):
            sec_num = sec["number"]
            sec_title = sec["title"]
            directive = sec.get("directive", "")
            content, tables, equations = _generate_section_payload(
                llm=llm,
                report=report,
                understanding=understanding,
                references=existing_refs,
                chapter_num=ch_num,
                chapter_title=ch_title,
                section_num=sec_num,
                section_title=sec_title,
                directive=directive,
            )
            content = _strip_first_person(content)
            all_generated_text.append(content)
            db.add(
                ReportSection(
                    report_id=report.id,
                    chapter_number=ch_num,
                    chapter_roman=ch_roman,
                    chapter_title=ch_title,
                    section_number=sec_num,
                    section_title=sec_title,
                    level=2,
                    order_index=order_idx,
                    content_markdown=content,
                    tables_json=tables,
                    equations_json=equations,
                    page_break_before=False,
                    ai_generated=True,
                )
            )
            order_idx += 1

            # Per 2.Chapters.docx Section 3.2: explain each architecture block in separate subsections
            if sec_num == "3.2":
                for mi, mod in enumerate((understanding.get("modules") or [])[:4], 1):
                    m_name = mod.get("name") if isinstance(mod, dict) else str(mod)
                    m_desc = mod.get("description") if isinstance(mod, dict) else f"Component responsible for {m_name}."
                    sub_num = f"3.2.{mi}"
                    sub_text = (
                        f"The {m_name} constitutes a core architectural layer within the proposed {report.title} system, as depicted in Figure 3.2. "
                        f"{m_desc} This module exposes deterministic interfaces to upstream and downstream components so that inputs are validated, "
                        f"intermediate representations remain traceable, and computational errors are isolated cleanly without disrupting overall system stability."
                    )
                    all_generated_text.append(sub_text)
                    db.add(
                        ReportSection(
                            report_id=report.id,
                            chapter_number=ch_num,
                            chapter_roman=ch_roman,
                            chapter_title=ch_title,
                            section_number=sub_num,
                            section_title=m_name,
                            level=3,
                            order_index=order_idx,
                            content_markdown=sub_text,
                            tables_json=[],
                            equations_json=[],
                            page_break_before=False,
                            ai_generated=True,
                        )
                    )
                    order_idx += 1

    db.commit()

    step(90, "Generating Abstract, Keywords, Acknowledgement, Abbreviations, and Symbols...")

    # 4. Populate Front Matter cleanly (preserving any user overrides)
    fm = copy.deepcopy(report.front_matter_json or {})
    full_blob = "\n".join(all_generated_text)
    if not fm.get("abstract"):
        fm["abstract"] = _generate_abstract(llm, report, understanding)
    if not fm.get("keywords"):
        fm["keywords"] = _generate_keywords(report, understanding)
    if not fm.get("abbreviations"):
        fm["abbreviations"] = _extract_abbreviations(full_blob, understanding.get("technologies") or [])
    if not fm.get("symbols"):
        fm["symbols"] = [
            {"symbol": "TP", "meaning": "True Positives — correctly predicted positive instances"},
            {"symbol": "TN", "meaning": "True Negatives — correctly predicted negative instances"},
            {"symbol": "FP", "meaning": "False Positives — negative instances incorrectly predicted as positive"},
            {"symbol": "FN", "meaning": "False Negatives — positive instances incorrectly predicted as negative"},
            {"symbol": "N", "meaning": "Total number of evaluated samples in the dataset split"},
        ]

    # Build official acknowledgement paragraphs from template config
    tpl_fm = tpl_cfg.get("front_pages", {}).get("templates", {})
    fac = report.faculty_info_json or {}
    inst = tpl_cfg.get("institution", {})
    is_group = len(report.students) > 1
    ack_key = "acknowledgement_paragraphs_plural" if is_group else "acknowledgement_paragraphs_singular"
    raw_ack = tpl_fm.get(ack_key) or []
    fmt_vars = {
        "guide_name": fac.get("guide_name") or "Project Guide",
        "coordinator_name": fac.get("coordinator_name") or inst.get("default_coordinator_name", "Dr. V. S. Karwande"),
        "hod_name": fac.get("hod_name") or inst.get("default_hod_name", "Dr. S. R. Zanwar"),
        "principal_name": fac.get("principal_name") or inst.get("default_principal_name", "Dr. G. B. Dongre"),
        "department_name": fac.get("department_name") or inst.get("department_name", "Department of Artificial Intelligence and Data Science"),
        "college_short_name": fac.get("college_short_name") or inst.get("college_short_name", "CSMSS's Chh. Shahu College of Engineering, Chhatrapati Sambhajinagar"),
    }
    if not fm.get("acknowledgement_paragraphs"):
        fm["acknowledgement_paragraphs"] = [p.format(**fmt_vars) for p in raw_ack]

    report.front_matter_json = fm
    report.status = "editing"
    db.commit()

    create_revision_snapshot(db, report, "Complete AI Report Generated (Mode A)", report.owner_id)
    step(100, "Complete report generated successfully")
    return {
        "sections_created": order_idx,
        "references_count": len(existing_refs),
        "llm_provider": llm.active_provider(),
    }


def regenerate_single_section(
    db: Session,
    report: Report,
    section: ReportSection,
    instructions: str = "",
    preserve_tables: bool = True,
) -> ReportSection:
    """Regenerate a single section without modifying any other chapter or section."""
    llm = LLMService(db)
    understanding = report.understanding_json or {}
    refs = (
        db.query(ReportReference)
        .filter(ReportReference.report_id == report.id)
        .order_by(ReportReference.citation_key)
        .all()
    )
    tpl_cfg = report.template_version.config_json
    directive = ""
    for ch in tpl_cfg.get("chapters", []):
        for s in ch.get("sections", []):
            if s["number"] == section.section_number:
                directive = s.get("directive", "")
    if instructions:
        directive = f"{directive}\nAdditional user instructions: {instructions}".strip()

    content, tables, equations = _generate_section_payload(
        llm=llm,
        report=report,
        understanding=understanding,
        references=refs,
        chapter_num=section.chapter_number,
        chapter_title=section.chapter_title,
        section_num=section.section_number,
        section_title=section.section_title,
        directive=directive,
    )
    section.content_markdown = _strip_first_person(content)
    if not preserve_tables or not section.tables_json:
        section.tables_json = tables
    if not section.equations_json and equations:
        section.equations_json = equations
    section.ai_generated = True
    db.commit()
    db.refresh(section)
    create_revision_snapshot(db, report, f"Regenerated Section {section.section_number} {section.section_title}", report.owner_id)
    return section


def _generate_abstract(llm: LLMService, report: Report, understanding: dict[str, Any]) -> str:
    if llm.is_live_llm_available():
        txt = llm.generate_text(
            "Write a formal 180-240 word academic project report abstract in third person (NO 'I', 'we', 'our'). "
            "Never fabricate experimental scores.",
            f"Title: {report.title}\nOverview: {understanding.get('project_overview')}\n"
            f"Problem: {understanding.get('problem_statement')}\nProposed: {understanding.get('proposed_system')}\n"
            f"Technologies: {understanding.get('technologies')}\nExpected Output: {understanding.get('expected_output')}",
            temperature=0.3,
            max_tokens=450,
        )
        if txt:
            return _strip_first_person(txt)

    algos = [a["name"] if isinstance(a, dict) else str(a) for a in (understanding.get("algorithms") or [])]
    techs = ", ".join((understanding.get("technologies") or ["Python"])[:5])
    return (
        f"{understanding.get('project_overview', '')} {understanding.get('problem_statement', '')}\n\n"
        f"To address these challenges, this project designs and implements {report.title} utilizing {techs} along with "
        f"{', '.join(algos[:2]) if algos else 'structured computational pipelines'}. {understanding.get('proposed_system', '')} "
        f"The methodology encompasses structured data acquisition, preprocessing, modular system architecture, and quantitative evaluation "
        f"against baseline approaches. {understanding.get('expected_output', '')}"
    ).strip()


def _generate_keywords(report: Report, understanding: dict[str, Any]) -> list[str]:
    kws: list[str] = []
    if report.domain:
        kws.append(report.domain)
    for a in (understanding.get("algorithms") or [])[:2]:
        kws.append(a["name"] if isinstance(a, dict) else str(a))
    for t in (understanding.get("technologies") or [])[:3]:
        if t not in kws:
            kws.append(t)
    if len(kws) < 4:
        kws.extend(["System Architecture", "Performance Evaluation"])
    return kws[:6]


def _generate_section_payload(
    llm: LLMService,
    report: Report,
    understanding: dict[str, Any],
    references: list[ReportReference],
    chapter_num: int,
    chapter_title: str,
    section_num: str,
    section_title: str,
    directive: str,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate structured prose, tables, and equations for an individual section."""
    tables: list[dict[str, Any]] = []
    equations: list[dict[str, Any]] = []

    ref_context = "\n".join(
        f"[{r.citation_key}] {r.authors} ({r.year}). {r.title}. {r.venue}. DOI: {r.doi or 'N/A'}"
        for r in references[:12]
    )

    # Structured tables strictly matching 2.Chapters.docx requirements
    if section_num == "2.1":
        rows = []
        for r in references[:10]:
            snippet = (r.abstract_snippet or "")[:110].strip()
            rows.append([
                f"[{r.citation_key}] {(r.authors.split(',')[0] if r.authors else 'Author')} ({r.year or 'N/A'})",
                r.title[:70],
                r.venue[:45] or r.source_db.upper(),
                snippet or "Domain methodology and experimental findings reported in source publication.",
                "Requires adaptation and domain-specific benchmarking for the target system.",
            ])
        if not rows:
            rows = [["[1]", "Add verified publications via Research Engine", "IEEE / Springer", "Pending literature fetch", "Pending gap verification"]]
        tables.append({
            "number": "2.1",
            "caption": "Table 2.1: Summary of Reviewed Literature",
            "headers": ["Author & Year", "Publication Title", "Venue / Source", "Core Contribution / Scope", "Observed Limitation"],
            "rows": rows,
        })

    elif section_num == "2.3":
        tables.append({
            "number": "2.2",
            "caption": "Table 2.2: Research Gap Analysis and Project Motivation",
            "headers": ["Gap ID", "Identified Limitation in Existing Studies", "Impact on Real-World Usage", "How Proposed System Addresses Gap"],
            "rows": [
                ["RG-1", "Limited domain generalization across heterogeneous real-world inputs", "Performance drops outside benchmark datasets", f"Modular preprocessing and validation pipeline tailored to {report.title}"],
                ["RG-2", "Fragmented end-to-end workflow without reproducible deployment", "High operational friction for practical users", "Unified architecture integrating ingestion, processing, evaluation, and reporting"],
                ["RG-3", "Insufficient error analysis and baseline transparency", "Difficult to verify reliability across edge cases", "Standardized metric suite and comparative baseline benchmarking in Chapter IV"],
                ["RG-4", "Scalability and latency constraints in interactive environments", "Delayed response under realistic workloads", "Optimized execution stack with clear computational complexity bounds"],
            ],
        })

    elif section_num == "3.4":
        techs = understanding.get("technologies") or ["Python 3.11", "FastAPI", "React", "PostgreSQL"]
        tables.append({
            "number": "3.1",
            "caption": "Table 3.1: Hardware Requirements Specification",
            "headers": ["Component", "Minimum Specification", "Recommended Specification", "Role in System"],
            "rows": [
                ["Processor (CPU)", "Intel Core i5 / AMD Ryzen 5 (4 Cores)", "Intel Core i7 / AMD Ryzen 7 (8+ Cores)", "Preprocessing, API execution, and inference"],
                ["Memory (RAM)", "8 GB DDR4", "16 GB – 32 GB DDR4/DDR5", "Dataset caching and model training"],
                ["Storage", "256 GB SSD", "512 GB NVMe SSD", "Datasets, model checkpoints, and reports"],
                ["GPU (Optional)", "Integrated Graphics", "NVIDIA CUDA-enabled GPU (6 GB+ VRAM)", "Accelerated deep learning training"],
            ],
        })
        tables.append({
            "number": "3.2",
            "caption": "Table 3.2: Software and Technology Stack",
            "headers": ["Layer / Category", "Technology / Framework", "Purpose in Project"],
            "rows": [
                [f"Component {i}", t, f"Supports implementation and execution of {report.title}"]
                for i, t in enumerate(techs[:8], 1)
            ],
        })

    elif section_num == "3.5":
        ds = understanding.get("dataset_info") or {}
        tables.append({
            "number": "3.3",
            "caption": "Table 3.3: Dataset Specification Summary",
            "headers": ["Attribute", "Description"],
            "rows": [
                ["Dataset Name", str(ds.get("name", "Project Dataset"))],
                ["Source", str(ds.get("source", "Confirmed project data source"))],
                ["Volume / Size", str(ds.get("size", "To be verified from final dataset"))],
                ["Key Features", str(ds.get("features", "Domain-relevant input attributes"))],
                ["Target Variable", str(ds.get("target", "Primary output label / prediction target"))],
                ["Validation Split Strategy", str(ds.get("split_strategy", "70% Train / 15% Validation / 15% Test"))],
            ],
        })

    elif section_num == "4.2":
        equations = [
            {
                "number": "(4.1)",
                "expression": "Accuracy = (TP + TN) / (TP + TN + FP + FN)",
                "explanation": "where TP, TN, FP, and FN denote True Positives, True Negatives, False Positives, and False Negatives, respectively.",
            },
            {
                "number": "(4.2)",
                "expression": "Precision = TP / (TP + FP)",
                "explanation": "quantifies the proportion of predicted positive instances that are genuinely positive.",
            },
            {
                "number": "(4.3)",
                "expression": "Recall = TP / (TP + FN)",
                "explanation": "measures sensitivity, i.e., the proportion of actual positive instances correctly identified.",
            },
            {
                "number": "(4.4)",
                "expression": "F1-Score = 2 × (Precision × Recall) / (Precision + Recall)",
                "explanation": "represents the harmonic mean of Precision and Recall, balancing false positives and false negatives.",
            },
        ]

    elif section_num == "4.3":
        exp = understanding.get("experimental_results") or []
        if exp:
            rows = [[str(r.get("model", "")), str(r.get("accuracy", "")), str(r.get("precision", "")), str(r.get("recall", "")), str(r.get("f1", ""))] for r in exp]
        else:
            rows = [
                ["Baseline Model", "Pending actual run", "Pending actual run", "Pending actual run", "Pending actual run"],
                ["Proposed System", "Pending actual run", "Pending actual run", "Pending actual run", "Pending actual run"],
            ]
        tables.append({
            "number": "4.1",
            "caption": "Table 4.1: Experimental Evaluation Summary (Replace Pending Cells with Verified Run Logs)",
            "headers": ["Model / Configuration", "Accuracy / Primary Metric", "Precision", "Recall", "F1-Score / Error Metric"],
            "rows": rows,
        })

    elif section_num == "4.4":
        tables.append({
            "number": "4.2",
            "caption": "Table 4.2: Comparative Analysis Against Baselines and Prior Approaches",
            "headers": ["Approach / Reference", "Core Technique", "Strengths", "Limitations", "Comparison Notes"],
            "rows": [
                ["Conventional Baseline", "Rule-based / Standard Linear Model", "Low computational overhead", "Limited non-linear capacity", "Reference lower bound"],
                [
                    f"Prior Literature [{references[0].citation_key}]" if references else "Prior Literature Benchmark",
                    (references[0].title[:42] if references else "Published Domain Method"),
                    "Established benchmark methodology",
                    "Not customized for integrated end-to-end workflow",
                    "Evaluated under comparable domain assumptions",
                ],
                [
                    f"Proposed {report.title[:30]}",
                    ", ".join((a["name"] if isinstance(a, dict) else str(a)) for a in (understanding.get("algorithms") or [])[:2]) or "Proposed Architecture",
                    "End-to-end modularity, rigorous validation, reproducible outputs",
                    "Requires domain-specific tuning on new distributions",
                    "Designed to resolve Research Gaps RG-1 through RG-4",
                ],
            ],
        })

    # If live LLM is available, generate rich academic narrative strictly respecting directives & no hallucination
    if llm.is_live_llm_available():
        sys_prompt = (
            "You are an expert academic technical writer preparing a college-compliant B.Tech/M.Tech engineering project report. "
            "STRICT RULES:\n"
            "1. Use formal, objective, third-person academic language. NEVER use first-person pronouns (I, we, our, my).\n"
            "2. Use past tense for completed implementation and future tense only for Future Scope.\n"
            "3. NEVER fabricate experimental metrics, accuracies, dataset counts, or fake citations. Only cite [k] keys provided in the Verified References list.\n"
            "4. Explicitly reference any accompanying Table, Figure, or Equation in the text BEFORE it appears.\n"
            "5. Write substantive, technically detailed paragraphs (350-550 words) tailored specifically to this project."
        )
        table_hint = ", ".join(t["caption"] for t in tables) if tables else "None"
        eq_hint = ", ".join(e["number"] for e in equations) if equations else "None"
        fig_hint = {
            "3.1": "Figure 3.1 (Process Flowchart)",
            "3.2": "Figure 3.2 (System Architecture)",
            "3.3": "Figure 3.3 (Methodology and Modeling Pipeline)",
            "3.5": "Figure 3.4 (Data Flow Diagram)",
        }.get(section_num, "None")

        user_prompt = (
            f"Project Title: {report.title}\nDomain: {report.domain}\n"
            f"Chapter {chapter_num}: {chapter_title}\nSection {section_num}: {section_title}\n"
            f"Official Section Directive: {directive}\n"
            f"Tables in this section (must be referenced in text): {table_hint}\n"
            f"Figures in this section (must be referenced in text): {fig_hint}\n"
            f"Equations in this section (must be referenced in text): {eq_hint}\n"
            f"Project Understanding:\n{understanding}\n\n"
            f"Verified References Available:\n{ref_context or 'None yet'}\n\n"
            "Write clean academic paragraphs (and numbered/bulleted lists only where appropriate for objectives or applications). "
            "Do NOT repeat the section heading at the top."
        )
        ai_text = llm.generate_text(sys_prompt, user_prompt, temperature=0.32, max_tokens=1600)
        if ai_text and len(ai_text) > 120:
            return ai_text.strip(), tables, equations

    # High-quality project-grounded deterministic academic prose fallback
    text = _build_grounded_section_text(report, understanding, references, section_num, section_title)
    return text, tables, equations


def _cite(refs: list[ReportReference], idx: int) -> str:
    if not refs:
        return ""
    r = refs[idx % len(refs)]
    return f"[{r.citation_key}]"


def _build_grounded_section_text(
    report: Report,
    u: dict[str, Any],
    refs: list[ReportReference],
    sec_num: str,
    sec_title: str,
) -> str:
    title = report.title
    domain = report.domain or "Artificial Intelligence and Data Science"
    overview = u.get("project_overview") or report.short_description or title
    prob = u.get("problem_statement") or report.problem_statement or f"key domain bottlenecks in {domain}"
    sol = u.get("proposed_system") or report.proposed_solution or f"a structured computational pipeline for {title}"
    objs = u.get("objectives") or []
    techs = u.get("technologies") or ["Python", "FastAPI", "React"]
    algos = u.get("algorithms") or []
    modules = u.get("modules") or []
    ds = u.get("dataset_info") or {}
    c1, c2, c3 = _cite(refs, 0), _cite(refs, 1), _cite(refs, 2)

    if sec_num == "1.1":
        return (
            f"Rapid advancements in {domain} have transformed how complex analytical and decision-support tasks are engineered across modern academic and industrial systems {c1}. "
            f"{overview} As data volumes and operational complexity expand, traditional manual or ad-hoc approaches struggle to deliver reproducible accuracy, scalability, and auditability {c2}.\n\n"
            f"Specifically, this project investigates the core engineering challenge underlying {title}: {prob} "
            f"Addressing this problem requires a systematic integration of structured data preparation, algorithmic modeling, and user-centric validation so that theoretical methods translate reliably into real-world deployment {c3}.\n\n"
            f"To bridge this gap, {sol} The significance of this work lies in unifying end-to-end engineering rigor with transparent evaluation criteria. "
            f"The subsequent sections formally define the project objectives, practical necessity, technical challenges, domain applications, and overall structure of this report."
        )

    if sec_num == "1.2":
        numbered = "\n".join(f"{i}. {o}" for i, o in enumerate(objs, 1))
        return (
            f"The primary technical and engineering objectives established for {title} are formulated to be measurable, verifiable, and aligned with the department evaluation criteria:\n\n"
            f"{numbered}\n\n"
            f"Each objective directly guides the architectural decisions presented in Chapter III and the quantitative evaluation protocols established in Chapter IV."
        )

    if sec_num == "1.3":
        return (
            f"The necessity of developing {title} arises from converging practical, technical, economic, and societal drivers within {domain} {c1}. "
            f"From a practical standpoint, stakeholders routinely encounter time-consuming manual processes that are prone to human inconsistency and slow turnaround times. "
            f"Automating these stages through a validated software architecture significantly reduces operational friction while preserving human oversight.\n\n"
            f"Technically, modern applications demand modular pipelines capable of handling noisy, heterogeneous inputs without silent degradation {c2}. "
            f"Economically, open-source tooling such as {', '.join(techs[:4])} minimizes licensing overhead while enabling scalable deployment in resource-constrained educational or enterprise environments. "
            f"Societally, improved accessibility and transparent decision support broaden the reach of high-precision {domain} systems to non-specialist users."
        )

    if sec_num == "1.4":
        return (
            f"Designing a production-capable implementation for {title} entails resolving several critical engineering and research challenges {c2}:\n\n"
            f"- Data Quality and Heterogeneity: Real-world inputs frequently contain missing attributes, structural noise, formatting inconsistencies, or class imbalance that degrade downstream reliability.\n"
            f"- Generalization vs. Overfitting: Models optimized solely on narrow benchmarks often exhibit performance degradation when deployed on unseen distributions {c3}.\n"
            f"- System Integration and Latency: Coordinating data preprocessing, algorithmic inference, persistent storage, and interactive visualization within responsive latency budgets requires careful architectural decoupling.\n"
            f"- Verification and Interpretability: Academic and real-world deployment demands verifiable outputs, transparent error analysis, and strict avoidance of ungrounded predictions."
        )

    if sec_num == "1.5":
        return (
            f"The modular architecture developed for {title} supports diverse real-world applications grouped by operational domain:\n\n"
            f"- Academic and Research Environments: Accelerating reproducible experimentation, structured benchmarking, and standardized technical evaluation within {domain}.\n"
            f"- Industry and Enterprise Operations: Automating repetitive analytical workflows, enhancing decision consistency, and integrating with existing software ecosystems via REST APIs.\n"
            f"- Decision Support and Monitoring: Providing interactive visual diagnostics, trend inspection, and traceable audit records for domain practitioners.\n"
            f"- Extensible Domain Adaptation: Serving as a configurable reference framework that can be adapted to adjacent datasets and problem formulations with minimal architectural rework."
        )

    if sec_num == "1.6":
        return (
            f"The remainder of this project report is organized systematically across five chapters to document the research context, system engineering, experimental evaluation, and conclusions:\n\n"
            f"Chapter I introduces the domain background, problem definition, measurable objectives, practical necessity, key challenges, and application areas of {title}.\n\n"
            f"Chapter II presents a thematic literature survey of contemporary peer-reviewed studies, synthesizes cross-study trends, and establishes the formal research gaps motivating this work.\n\n"
            f"Chapter III details the system development lifecycle, including process workflows, layered system architecture, core algorithms, hardware/software technology stack, and dataset specifications.\n\n"
            f"Chapter IV documents dataset preprocessing, split strategies, mathematical definitions of evaluation metrics, quantitative result analysis, and comparative benchmarking.\n\n"
            f"Chapter V concludes the report by summarizing achieved objectives, honestly examining technical limitations, and outlining concrete avenues for future enhancement."
        )

    if sec_num == "2.1":
        paper_paras = []
        if refs:
            for idx, r in enumerate(refs[:8]):
                snippet = (r.abstract_snippet or "").strip()
                desc_part = f" The study examines: {snippet[:220]}..." if snippet else f" Published in {r.venue or r.source_db}, this work contributes relevant domain methodology."
                paper_paras.append(
                    f"In [{r.citation_key}], {r.authors} ({r.year or 'N/A'}) presented “{r.title}”.{desc_part} "
                    f"While the work establishes a clear methodological baseline, adapting its design to an integrated, end-to-end system for {title} requires explicit handling of domain constraints and reproducibility."
                )
        else:
            paper_paras.append(
                f"Existing research in {domain} spans classical statistical pipelines, feature-engineered machine learning models, and modern deep learning architectures. "
                f"Use the integrated Research & Citation Manager to attach additional verified IEEE, Springer, and ACM publications tailored to your exact sub-domain."
            )
        return (
            f"A structured thematic review of recent peer-reviewed literature was conducted to evaluate established algorithms, benchmark datasets, and evaluation practices relevant to {title}. "
            f"Table 2.1 summarizes the key publications analyzed across methodology, data scope, and limitations.\n\n"
            + "\n\n".join(paper_paras[:4])
            + "\n\nCollectively, the reviewed publications listed in Table 2.1 demonstrate rapid progress in algorithmic performance while revealing recurring operational gaps in deployment readiness, data preprocessing transparency, and standardized comparative evaluation."
        )

    if sec_num == "2.2":
        return (
            f"Synthesizing the studies reviewed in Section 2.1 and tabulated in Table 2.1 highlights three dominant methodological trends in {domain}. "
            f"First, recent contributions increasingly favor modular, end-to-end pipelines that couple domain-specific preprocessing directly with automated representation learning {c1}. "
            f"Second, evaluation practices have matured beyond single aggregate scores toward multi-metric reporting encompassing precision, recall, F1-score, error distributions, and computational efficiency {c2}.\n\n"
            f"Third, despite strong offline benchmark numbers, a substantial share of published prototypes omit reproducible software engineering practices such as strict leakage prevention, configurable templates, and user-facing validation workflows {c3}. "
            f"These synthesized observations directly inform the architectural priorities adopted in Chapter III."
        )

    if sec_num == "2.3":
        return (
            f"Based on the critical literature synthesis, four major research and engineering gaps were identified. Table 2.2 maps each identified limitation to its practical impact and the targeted design response implemented in {title}.\n\n"
            f"The primary motivation for this work is to close these gaps simultaneously rather than optimizing an isolated component in vacuum. "
            f"By combining clean data pipelines, well-justified algorithmic choices, structured verification, and accessible user workflows, {title} delivers a cohesive system suitable for both academic evaluation and practical adoption."
        )

    if sec_num == "3.1":
        mod_list = ", ".join((m["name"] if isinstance(m, dict) else str(m)) for m in modules[:5])
        return (
            f"The system development methodology for {title} follows a structured, iterative engineering lifecycle progressing from problem formalization and data ingestion through modeling, validation, and user delivery. "
            f"Figure 3.1 illustrates the complete end-to-end process flowchart, depicting input acquisition, validation checkpoints, core computation, iterative parameter refinement, and final output generation.\n\n"
            f"Execution proceeds sequentially across the primary functional stages: {mod_list}. "
            f"Each stage enforces explicit schema validation and deterministic error handling so that malformed inputs are flagged early rather than propagating silent inconsistencies into downstream analytics. "
            f"As shown in Figure 3.1, an internal quality-verification loop enables iterative tuning whenever validation thresholds are not satisfied."
        )

    if sec_num == "3.2":
        return (
            f"To ensure maintainability, separation of concerns, and horizontal extensibility, {title} is organized into a four-tier layered software architecture. "
            f"Figure 3.2 presents the high-resolution system architecture diagram illustrating the presentation layer, application orchestration services, intelligence/computation engine, and persistent data storage layer.\n\n"
            f"Decoupling user interaction from core algorithmic execution allows individual analytical components to be upgraded, tested, or benchmarked independently without disrupting frontend interfaces or database integrity. "
            f"The subsequent subsections (3.2.1 onward) examine the specific responsibilities and data interfaces of each primary architectural block illustrated in Figure 3.2."
        )

    if sec_num == "3.3":
        algo_blocks = []
        for idx, a in enumerate(algos, 1):
            if isinstance(a, dict):
                algo_blocks.append(
                    f"Algorithm {idx} — {a.get('name', 'Core Algorithm')}: {a.get('role', '')}. "
                    f"Selection Justification: {a.get('justification', 'Provides reliable performance and interpretability for the target domain.')}"
                )
            else:
                algo_blocks.append(f"Algorithm {idx} — {a}: Selected to support core analytical processing in {title}.")
        return (
            f"The algorithmic design of {title} balances predictive capability, computational efficiency, and interpretability. "
            f"Figure 3.3 depicts the overarching modeling and evaluation workflow, illustrating how raw features transition through preprocessing, training/inference, hyperparameter tuning, and evaluation.\n\n"
            + "\n\n".join(algo_blocks)
            + "\n\nDuring execution, time and space complexity are controlled through vectorized matrix operations, batched processing, and bounded memory buffers. "
            f"Algorithmic hyperparameters and configuration thresholds are externalized so experiments remain reproducible across evaluation runs {c2}."
        )

    if sec_num == "3.4":
        return (
            f"Selecting an appropriate hardware and software stack is essential for reproducible development, reliable testing, and smooth deployment of {title}. "
            f"Table 3.1 outlines the minimum and recommended hardware specifications required for training, inference, and interactive execution, while Table 3.2 details the software frameworks, programming languages, and supporting libraries utilized across the implementation.\n\n"
            f"Open-source, widely maintained technologies ({', '.join(techs[:6])}) were prioritized to maximize community support, security patching, cross-platform portability, and ease of inspection during academic evaluation."
        )

    if sec_num == "3.5":
        return (
            f"Reliable data representation forms the foundation of empirical validation in {title}. "
            f"Table 3.3 summarizes the dataset provenance, record dimensions, input features, target specification, and validation split strategy, while Figure 3.4 illustrates the Level-1 Data Flow Diagram detailing how data moves between external users, processing modules, and persistent stores.\n\n"
            f"Dataset inspection focuses on verifying schema completeness, class balance, outlier distributions, and temporal or group boundaries prior to modeling. "
            f"Where additional domain samples or visual dataset examples are captured during execution, they can be attached directly into this section via the document editor."
        )

    if sec_num == "4.1":
        return (
            f"Data preprocessing prepares raw inputs into clean, consistent numerical or structured tensors suitable for algorithmic modeling while strictly preventing data leakage {c1}. "
            f"The preprocessing pipeline handles missing values via principled imputation, removes exact duplicates, standardizes continuous feature scales, and encodes categorical attributes consistently.\n\n"
            f"To guarantee unbiased generalization estimates, the dataset is partitioned according to the split protocol documented in Table 3.3 ({ds.get('split_strategy', '70% Training / 15% Validation / 15% Testing')}). "
            f"All scaling parameters, tokenizers, and feature transformers are fitted exclusively on the training partition and subsequently applied to validation and test splits, eliminating target or distribution leakage across folds {c3}."
        )

    if sec_num == "4.2":
        return (
            f"Evaluating {title} requires mathematically well-defined metrics capable of capturing both overall correctness and class- or error-specific behavior. "
            f"Equations (4.1) through (4.4) formally define the primary quantitative performance metrics adopted in this study.\n\n"
            f"Accuracy, defined in Equation (4.1), measures the overall fraction of correct predictions across all evaluated samples. "
            f"Because accuracy alone can be misleading under class imbalance, Precision (Equation (4.2)) and Recall (Equation (4.3)) are evaluated jointly to quantify false-positive control and sensitivity, respectively. "
            f"Finally, the F1-Score defined in Equation (4.4) provides a single balanced harmonic indicator when precision-recall trade-offs are critical."
        )

    if sec_num == "4.3":
        status_note = u.get("actual_implementation_status") or ""
        return (
            f"Quantitative evaluation results are structured in Table 4.1 to support transparent statistical interpretation and error analysis. "
            f"Implementation Verification Status: {status_note}\n\n"
            f"In strict adherence to academic integrity guidelines, this system never fabricates experimental accuracies or synthetic benchmark scores. "
            f"All cells marked as pending in Table 4.1 should be populated directly from executed experiment logs, confusion matrices, or evaluation scripts via the live editor before final submission. "
            f"Once populated, error analysis should examine misclassified or high-residual cases to diagnose boundary sensitivity, feature noise, and potential overfitting."
        )

    if sec_num == "4.4":
        return (
            f"To contextualize engineering effectiveness, Table 4.2 presents a structured comparative analysis contrasting a conventional baseline, relevant prior literature {c1}, and the proposed {title} system across methodology, operational strengths, and known constraints.\n\n"
            f"Comparing approaches under identical preprocessing rules, dataset splits, and evaluation equations ensures fair attribution of performance gains. "
            f"As highlighted in Table 4.2, the proposed architecture prioritizes end-to-end reproducibility, modular extensibility, and transparent verification alongside competitive core predictive performance."
        )

    if sec_num == "5.1":
        return (
            f"This project presented the design, structured methodology, and implementation framework of {title} within the domain of {domain}. "
            f"Beginning with a systematic review of peer-reviewed literature and formal research gap analysis, the project established clear measurable objectives and translated them into a modular four-layer software architecture.\n\n"
            f"The implemented solution integrates validated data ingestion, structured preprocessing, core algorithmic processing ({', '.join((a['name'] if isinstance(a, dict) else str(a)) for a in algos[:2]) or 'analytical modeling'}), and standardized quantitative evaluation protocols. "
            f"Overall, the system demonstrates a maintainable, reproducible engineering foundation ready for faculty review and iterative refinement."
        )

    if sec_num == "5.2":
        return (
            f"While {title} satisfies its core architectural and academic objectives, an honest engineering assessment identifies several current limitations:\n\n"
            f"- Dataset Coverage: Generalization remains bounded by the diversity, volume, and representativeness of the training and validation datasets available during the project timeline.\n"
            f"- Computational Constraints: Execution on standard student workstation hardware constrains large-scale hyperparameter sweeps and high-concurrency stress testing.\n"
            f"- External Integration Dependencies: Real-world production rollouts require extended longitudinal monitoring to detect concept drift and evolving edge cases.\n\n"
            f"Future work will focus on expanding multi-source benchmark datasets, incorporating automated model-drift detection and continuous retraining pipelines, optimizing inference latency for edge or cloud deployment, and conducting broader user-acceptance evaluations across institutional cohorts."
        )

    return (
        f"This section documents {sec_title} for {title} in alignment with the approved college template guidelines. "
        f"All architectural components, methodological choices, and empirical findings are organized to maintain consistent terminology, formal third-person academic tone, and verifiable references."
    )
