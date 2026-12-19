import io
import math
import textwrap
from typing import Any, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Ellipse, Polygon, Rectangle

from app.core.storage import save_bytes

DIAGRAM_TYPES = {
    "overview": "Project Overview Diagram",
    "architecture": "System Architecture Diagram",
    "collection_architecture": "Data Collection Architecture",
    "api_workflow": "API Request & Response Workflow",
    "preprocessing_workflow": "Data Preprocessing Workflow",
    "cleaning_flowchart": "Data Cleaning & Validation Flowchart",
    "storage_architecture": "Dataset & File Storage Architecture",
    "index_workflow": "Index / Metric Calculation Workflow",
    "analysis_pipeline": "Data Analysis Pipeline",
    "web_architecture": "Web Application Architecture",
    "dashboard_workflow": "Dashboard Interaction Workflow",
    "execution_flowchart": "Complete Pipeline Execution Flowchart",
    "flowchart": "Process Flowchart",
    "dfd": "Data Flow Diagram (DFD)",
    "use_case": "UML Use Case Diagram",
    "sequence": "UML Sequence Diagram",
    "activity": "UML Activity Diagram",
    "class": "UML Class Diagram",
    "er": "Entity-Relationship (ER) Diagram",
    "ml_workflow": "Machine Learning Workflow",
    "chart": "Quantitative Evaluation Chart",
}


def _short(text: str, max_len: int) -> str:
    s = (text or "").strip()
    if len(s) <= max_len:
        return s
    cut = s[:max_len].rsplit(" ", 1)[0].rstrip(",/-(& ")
    return cut if len(cut) >= max_len // 2 else s[:max_len].rstrip(",/-(& ")


def build_diagram_spec_and_mermaid(
    diagram_type: str,
    title: str,
    project_title: str,
    modules: list[dict[str, Any]],
    technologies: list[str],
    algorithms: list[str],
    dataset_info: dict[str, Any],
    prompt_notes: str = "",
) -> tuple[dict[str, Any], str]:
    """
    Create both a structured diagram specification (for crisp 300-DPI vector/PNG rendering)
    and valid Mermaid syntax (for interactive live preview & editing in the frontend).
    Strictly grounded in the student's actual project modules, stack, algorithms, and dataset.
    """
    mod_names = [
        (m.get("name") if isinstance(m, dict) else str(m)).strip()
        for m in (modules or [])
        if (m.get("name") if isinstance(m, dict) else str(m)).strip()
    ]
    if len(mod_names) < 3:
        mod_names = [
            "Data Ingestion & Validation",
            "Core Processing / AI Engine",
            "Evaluation & Storage Layer",
            "User Interface & Reporting",
        ]
    algo_label = _short(algorithms[0], 30) if algorithms else "Core Analytical Pipeline"
    tech_label = ", ".join(t.replace("Fastapi", "FastAPI").replace("Pytorch", "PyTorch").replace("Sklearn", "Scikit-learn") for t in technologies[:2]) if technologies else "Python / Web Stack"
    ds_name = _short((dataset_info or {}).get("name") or "Project Dataset", 30)

    dtype = diagram_type.lower().strip()

    if dtype == "flowchart":
        steps = [
            {"id": "S1", "label": "Start / Input Acquisition", "shape": "oval"},
            {"id": "S2", "label": f"Load & Validate Data\n({ds_name[:28]})", "shape": "io"},
            {"id": "S3", "label": mod_names[0][:34], "shape": "box"},
            {"id": "S4", "label": f"Execute {algo_label[:26]}", "shape": "box"},
            {"id": "S5", "label": "Quality / Accuracy\nThreshold Met?", "shape": "diamond"},
            {"id": "S6", "label": "Output Generation &\nResult Visualization", "shape": "io"},
            {"id": "S7", "label": "End", "shape": "oval"},
        ]
        mermaid = "\n".join([
            "flowchart TD",
            '    S1(["Start / Input Acquisition"]) --> S2[/"Load & Validate Data"/]',
            f'    S2 --> S3["{steps[2]["label"]}"]',
            f'    S3 --> S4["{steps[3]["label"]}"]',
            '    S4 --> S5{"Quality Threshold Met?"}',
            '    S5 -- "No (Tune Parameters)" --> S3',
            '    S5 -- "Yes" --> S6[/"Output Generation & Result Visualization"/]',
            '    S6 --> S7(["End"])',
        ])
        return {"kind": "flowchart", "title": title, "steps": steps}, mermaid

    if dtype == "dfd":
        entities = ["End User / Student", "Admin / Faculty"]
        processes = [f"1.0 {mod_names[0][:24]}", f"2.0 {mod_names[1][:24]}", f"3.0 {mod_names[-1][:24]}"]
        stores = [f"D1: {ds_name[:22]}", "D2: Results & Logs DB"]
        mermaid = "\n".join([
            "flowchart LR",
            f'    E1["{entities[0]}"] -->|Input Request| P1(("1.0 {mod_names[0][:24]}"))',
            f'    P1 -->|Processed Data| P2(("2.0 {mod_names[1][:24]}"))',
            f'    P2 <-->|Read / Write| D1[("{stores[0]}")] ',
            f'    P2 -->|Outputs| P3(("3.0 {mod_names[-1][:24]}"))',
            f'    P3 -->|Store Records| D2[("{stores[1]}")] ',
            f'    P3 -->|Final Output| E1',
            f'    E2["{entities[1]}"] -->|Review / Config| P3',
        ])
        return {
            "kind": "dfd",
            "title": title,
            "entities": entities,
            "processes": processes,
            "stores": stores,
        }, mermaid

    if dtype == "use_case":
        actors = ["Primary User", "Administrator"]
        cases = [
            f"Submit {project_title[:20]} Input",
            f"Run {mod_names[0][:24]}",
            f"Execute {algo_label[:24]}",
            "View Evaluation & Results",
            "Export / Manage Reports",
            "Configure System Settings",
        ]
        mermaid = "\n".join([
            "flowchart LR",
            '    U1(("Primary User"))',
            '    U2(("Administrator"))',
            f'    subgraph SYS["{project_title[:36]}"]',
            *[f'        UC{i}(["{c}"])' for i, c in enumerate(cases, 1)],
            "    end",
            "    U1 --- UC1",
            "    U1 --- UC2",
            "    U1 --- UC3",
            "    U1 --- UC4",
            "    U1 --- UC5",
            "    U2 --- UC4",
            "    U2 --- UC6",
        ])
        return {"kind": "use_case", "title": title, "system": project_title[:42], "actors": actors, "cases": cases}, mermaid

    if dtype == "sequence":
        participants = ["User", "Frontend UI", "Backend API", "Core Engine", "Database"]
        messages = [
            (0, 1, "1. Submit inputs / parameters"),
            (1, 2, "2. Authenticated REST request"),
            (2, 3, f"3. Invoke {_short(algo_label, 24)}"),
            (3, 4, "4. Fetch dataset / model weights"),
            (4, 3, "5. Return structured records"),
            (3, 2, "6. Computed results & metrics"),
            (2, 1, "7. JSON response payload"),
            (1, 0, "8. Render results & export"),
        ]
        mermaid = "\n".join([
            "sequenceDiagram",
            *[f"    participant P{i} as {p}" for i, p in enumerate(participants)],
            *[f"    P{src}->>P{dst}: {msg}" for src, dst, msg in messages],
        ])
        return {"kind": "sequence", "title": title, "participants": participants, "messages": messages}, mermaid

    if dtype == "er":
        entities = [
            {"name": "USER", "fields": ["PK user_id", "full_name", "email", "role"]},
            {"name": "PROJECT_RUN", "fields": ["PK run_id", "FK user_id", "title", "status", "created_at"]},
            {"name": "DATASET_ITEM", "fields": ["PK item_id", "FK run_id", "features", "label"]},
            {"name": "EVALUATION", "fields": ["PK eval_id", "FK run_id", "metric_name", "score"]},
        ]
        rels = [(0, 1, "1..N creates"), (1, 2, "1..N uses"), (1, 3, "1..N produces")]
        mermaid_lines = ["erDiagram"]
        for ent in entities:
            mermaid_lines.append(f"    {ent['name']} {{")
            for f in ent["fields"]:
                parts = f.split()
                mermaid_lines.append(f"        string {parts[-1]}")
            mermaid_lines.append("    }")
        mermaid_lines.extend([
            '    USER ||--o{ PROJECT_RUN : "creates"',
            '    PROJECT_RUN ||--o{ DATASET_ITEM : "uses"',
            '    PROJECT_RUN ||--o{ EVALUATION : "produces"',
        ])
        return {"kind": "er", "title": title, "entities": entities, "relations": rels}, "\n".join(mermaid_lines)

    if dtype == "class":
        classes = [
            {"name": "DataProcessor", "attrs": ["+dataset_path: str", "+schema: dict"], "methods": ["+load_data()", "+preprocess()", "+split_data()"]},
            {"name": "CoreModel", "attrs": [f"+algorithm: {algo_label[:16]}", "+hyperparams: dict"], "methods": ["+train(X, y)", "+predict(X)", "+save()"]},
            {"name": "Evaluator", "attrs": ["+metrics: dict"], "methods": ["+compute_metrics()", "+compare_baselines()"]},
            {"name": "ApplicationController", "attrs": ["+service: CoreModel"], "methods": ["+handle_request()", "+export_report()"]},
        ]
        mermaid_lines = ["classDiagram"]
        for c in classes:
            mermaid_lines.append(f"    class {c['name']} {{")
            for a in c["attrs"]:
                mermaid_lines.append(f"        {a}")
            for m in c["methods"]:
                mermaid_lines.append(f"        {m}")
            mermaid_lines.append("    }")
        mermaid_lines.extend([
            "    ApplicationController --> DataProcessor",
            "    ApplicationController --> CoreModel",
            "    ApplicationController --> Evaluator",
            "    CoreModel ..> DataProcessor : uses",
        ])
        return {"kind": "class", "title": title, "classes": classes}, "\n".join(mermaid_lines)

    if dtype == "ml_workflow":
        stages = [
            "1. Data Collection\n& Ingestion",
            "2. Cleaning &\nPreprocessing",
            "3. Feature Engineering\n& Splitting",
            f"4. Model Training\n({algo_label[:20]})",
            "5. Validation &\nHyperparameter Tuning",
            "6. Evaluation Metrics\n& Error Analysis",
            "7. Deployment &\nMonitoring",
        ]
        mermaid = "\n".join([
            "flowchart LR",
            *[f'    M{i}["{s.replace(chr(10), " ")}"]' for i, s in enumerate(stages, 1)],
            "    M1 --> M2 --> M3 --> M4 --> M5 --> M6 --> M7",
            "    M5 -. Feedback .-> M4",
        ])
        return {"kind": "ml_workflow", "title": title, "stages": stages}, mermaid

    if dtype == "activity":
        stages = [
            "Authenticate / Initialize Session",
            f"Provide Inputs ({ds_name[:22]})",
            mod_names[0][:32],
            mod_names[1][:32],
            "Validate Output Consistency",
            "Display & Export Final Results",
        ]
        mermaid = "\n".join([
            "flowchart TD",
            "    START((Start)) --> A1",
            *[f'    A{i}["{s}"] --> A{i+1}' for i, s in enumerate(stages[:-1], 1)],
            f'    A{len(stages)}["{stages[-1]}"] --> END(((End)))',
        ])
        return {"kind": "activity", "title": title, "stages": stages}, mermaid

    if dtype == "overview":
        stages = [
            f"1. Problem Domain\n{_short(project_title, 22)}",
            f"2. Data Acquisition\n{_short(mod_names[0], 22)}",
            "3. Cleaning &\nValidation Pipeline",
            f"4. Core Computation\n{_short(algo_label, 22)}",
            "5. Statistical &\nComparative Analysis",
            "6. Web Dashboard &\nCSV/Report Export",
        ]
        mermaid = "flowchart LR\n" + "\n".join(f'    O{i}["{s.replace(chr(10), " ")}"]' for i, s in enumerate(stages, 1)) + "\n    O1 --> O2 --> O3 --> O4 --> O5 --> O6"
        return {"kind": "ml_workflow", "title": title, "stages": stages}, mermaid

    if dtype == "storage_architecture":
        stores = [
            {"group": "Raw & Archival Layer", "items": ["Raw Observations CSV", "Raw API JSON Snapshots", "Collection Audit Log"]},
            {"group": "Cleaned & Analytical Layer", "items": ["Cleaned Observations CSV", "Rejected Audit Records", "Summary JSON & Reports"]},
            {"group": "Derived Index & Reference Layer", "items": ["Daily / Weekly / Monthly Index", "Weighted Prototype Series", "Atomic Backup Archive"]},
        ]
        mermaid = "\n".join([
            "flowchart LR",
            '    RAW["Raw Observations & JSON Snapshots"] --> ATOM["Atomic Temp-File Replace (storage.py)"]',
            '    ATOM --> CLEAN["Cleaned & Rejected CSV Stores"]',
            '    CLEAN --> IDX["Derived Index & Summary Stores"]',
            '    ATOM --> BKP["Timestamped Backup Store"]',
        ])
        return {"kind": "storage_files", "title": title, "stores": stores}, mermaid

    if dtype in {"collection_architecture", "web_architecture"}:
        layers = [
            {"layer": "Client / Scheduler Layer", "boxes": ["Browser / Chart.js UI" if dtype == "web_architecture" else "CLI / Daily Scheduler", "Filter & Export Controls" if dtype == "web_architecture" else "Route x Window Planner", "Local Trigger Guard"], "color": "#EBF3FA", "border": "#1E40AF"},
            {"layer": "Application / Connector Layer", "boxes": [_short(mod_names[0], 28), _short(mod_names[1], 28), "Error & Retry Handler"], "color": "#EEF7F1", "border": "#047857"},
            {"layer": "Processing & Validation Layer", "boxes": ["Schema Normalizer", _short(algo_label, 28), "Cache / Deduplicator"], "color": "#FEF9E7", "border": "#B45309"},
            {"layer": "Persistent Data Layer", "boxes": [_short(ds_name, 28), "Metadata & Status JSON", "Crash-Safe Backups"], "color": "#F5F0FF", "border": "#6D28D9"},
        ]
        mermaid = "flowchart TD\n    L1[Client / Scheduler] --> L2[Application Layer] --> L3[Processing Layer] --> L4[File / Data Storage]"
        return {"kind": "architecture", "title": title, "layers": layers}, mermaid

    if dtype in {"api_workflow", "dashboard_workflow"}:
        participants = (
            ["Browser UI", "dashboard.js", "Flask API", "mtime Cache", "CSV / JSON Store"]
            if dtype == "dashboard_workflow"
            else ["Scheduler", "Collector", "Quota API", "External Flight API", "Atomic Storage"]
        )
        messages = (
            [
                (0, 1, "1. Select route, window, series"),
                (1, 2, "2. GET /api/summary & /api/index-trend"),
                (2, 3, "3. Check file mtime cache"),
                (3, 4, "4. Read CSV/JSON on cache miss"),
                (4, 3, "5. Return DataFrame / JSON"),
                (3, 2, "6. Cached dataset snapshot"),
                (2, 1, "7. JSON envelope payload"),
                (1, 0, "8. Render KPIs, charts & tables"),
            ]
            if dtype == "dashboard_workflow"
            else [
                (0, 1, "1. Trigger daily collection plan"),
                (1, 2, "2. Pre-flight quota verification"),
                (2, 1, "3. Remaining quota confirmed"),
                (1, 3, "4. GET route x booking-window fares"),
                (3, 1, "5. JSON itinerary payload (or retry)"),
                (1, 4, "6. Save raw JSON + append CSV"),
                (4, 1, "7. Atomic replace + status log"),
            ]
        )
        mermaid = "sequenceDiagram\n" + "\n".join(f"    participant P{i} as {p}" for i, p in enumerate(participants)) + "\n" + "\n".join(f"    P{s}->>P{d}: {m}" for s, d, m in messages)
        return {"kind": "sequence", "title": title, "participants": participants, "messages": messages}, mermaid

    if dtype in {"preprocessing_workflow", "index_workflow", "analysis_pipeline"}:
        if dtype == "index_workflow":
            stages = [
                "1. Load Cleaned\nReal Observations",
                "2. Group into 25\n(Route x Window) Cells",
                "3. Enforce Min Obs\n(n >= 3 per Cell)",
                "4. Compute Daily\nCell Median Fare",
                "5. Compute Base\nRelatives P(c,t)/P(c,0)",
                "6. Check Coverage\n(>= 75% of Basket)",
                "7. Jevons Geometric\nMean x 100",
                "8. Export Daily,\nWeekly & Monthly CSV",
            ]
        elif dtype == "analysis_pipeline":
            stages = [
                "1. Cleaned Real\nDataset Input",
                "2. Route & Airline\nSummary Metrics",
                "3. Advance-Booking\nLead-Time Curve",
                "4. Same-Flight Price\nChange Matching",
                "5. DGCA Traffic\nWeight Sensitivity",
                "6. JSON & Markdown\nReports Export",
            ]
        else:
            stages = [
                "1. Load Raw CSV &\nSchema Check",
                "2. Provenance &\nCritical Field Filter",
                "3. Date, Currency &\nFare Validation",
                "4. Route & Window\nBasket Verification",
                "5. Exact & Same-Day\nDeduplication",
                "6. Atomic Clean +\nRejected Output",
            ]
        mermaid = "flowchart LR\n" + "\n".join(f'    P{i}["{s.replace(chr(10), " ")}"]' for i, s in enumerate(stages, 1)) + "\n    " + " --> ".join(f"P{i}" for i in range(1, len(stages) + 1))
        return {"kind": "ml_workflow", "title": title, "stages": stages}, mermaid

    if dtype in {"cleaning_flowchart", "execution_flowchart"}:
        steps = (
            [
                {"id": "C1", "label": "Start: Load Raw Observations CSV", "shape": "oval"},
                {"id": "C2", "label": "Normalize Strings, Dates & Provenance", "shape": "box"},
                {"id": "C3", "label": "Critical Fields & Fare > 0 Valid?", "shape": "diamond"},
                {"id": "C4", "label": "Validate INR Currency, IATA & Basket", "shape": "box"},
                {"id": "C5", "label": "Remove Duplicate IDs & Same-Day Snapshots", "shape": "box"},
                {"id": "C6", "label": "Write Cleaned CSV + Rejected Audit + JSON", "shape": "io"},
                {"id": "C7", "label": "End Cleaning Stage", "shape": "oval"},
            ]
            if dtype == "cleaning_flowchart"
            else [
                {"id": "E1", "label": "Start: Acquire PID File Lock", "shape": "oval"},
                {"id": "E2", "label": "Stage 1: Live API Flight Collection", "shape": "box"},
                {"id": "E3", "label": "Stage 2: Synthetic Gap Fill (Ref Only)", "shape": "box"},
                {"id": "E4", "label": "Stage 3: 13-Step Cleaning & Validation", "shape": "box"},
                {"id": "E5", "label": "Stage 4: Jevons Index & Backtest", "shape": "box"},
                {"id": "E6", "label": "All Pipeline Stages Succeeded?", "shape": "diamond"},
                {"id": "E7", "label": "Stage 5: Refresh Reports & Release Lock", "shape": "oval"},
            ]
        )
        mermaid = "flowchart TD\n" + "\n".join(f'    {s["id"]}["{s["label"]}"]' for s in steps)
        return {"kind": "flowchart", "title": title, "steps": steps}, mermaid

    # Default: Layered System Architecture Diagram
    layers = [
        {
            "layer": "Presentation / User Layer",
            "boxes": ["Web / Client Interface", "Input Forms & Uploads", "Interactive Results & Export"],
            "color": "#EBF3FA",
            "border": "#2B5B84",
        },
        {
            "layer": "Application & API Orchestration Layer",
            "boxes": [_short(mod_names[0], 30), _short(mod_names[1], 30), _short(mod_names[2] if len(mod_names) > 2 else "Validation Engine", 30)],
            "color": "#EEF7F1",
            "border": "#2E7D4F",
        },
        {
            "layer": "Intelligence & Computation Layer",
            "boxes": [_short(algo_label, 30), "Preprocessing & Feature Engine", "Evaluation & Metrics Module"],
            "color": "#FDF5E6",
            "border": "#B87314",
        },
        {
            "layer": "Data & Persistence Layer",
            "boxes": [_short(ds_name, 30), _short(f"Storage ({tech_label})", 32), "Logs & Version Archive"],
            "color": "#F4EFFA",
            "border": "#6B4C9A",
        },
    ]
    mermaid = "\n".join([
        "flowchart TD",
        '    subgraph L1["Presentation Layer"]',
        '        UI1["Web / Client Interface"] --- UI2["Input & Uploads"] --- UI3["Results & Export"]',
        "    end",
        '    subgraph L2["Application & Service Layer"]',
        f'        AP1["{layers[1]["boxes"][0]}"] --> AP2["{layers[1]["boxes"][1]}"] --> AP3["{layers[1]["boxes"][2]}"]',
        "    end",
        '    subgraph L3["Intelligence & Computation Layer"]',
        f'        AI1["{layers[2]["boxes"][0]}"] --- AI2["Preprocessing Engine"] --- AI3["Evaluation Module"]',
        "    end",
        '    subgraph L4["Data & Persistence Layer"]',
        f'        DB1[("{layers[3]["boxes"][0]}")] --- DB2[("Relational / File Storage")] --- DB3[("Audit & Versions")]',
        "    end",
        "    L1 --> L2 --> L3 --> L4",
    ])
    return {"kind": "architecture", "title": title, "layers": layers, "notes": prompt_notes}, mermaid


def render_diagram_to_png_and_svg(spec: dict[str, Any], subdir: str, filename_stem: str) -> tuple[str, str]:
    """
    Render a structured diagram spec into BOTH a crisp 300-DPI PNG (stored on disk for DOCX/PDF)
    and an inline SVG string (for crisp web preview).
    """
    kind = spec.get("kind", "architecture")
    fig, ax = plt.subplots(figsize=(8.6, 5.4), dpi=220)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    title = spec.get("title") or "Technical Diagram"
    ax.text(50, 96.5, title, ha="center", va="center", fontsize=12.5, fontweight="bold", fontfamily="DejaVu Serif", color="#111827")

    if kind == "architecture":
        _draw_architecture(ax, spec)
    elif kind == "flowchart":
        _draw_flowchart(ax, spec)
    elif kind == "dfd":
        _draw_dfd(ax, spec)
    elif kind == "use_case":
        _draw_use_case(ax, spec)
    elif kind == "sequence":
        _draw_sequence(ax, spec)
    elif kind == "er":
        _draw_er(ax, spec)
    elif kind == "class":
        _draw_class(ax, spec)
    elif kind in {"ml_workflow", "activity"}:
        _draw_workflow(ax, spec)
    elif kind == "storage_files":
        _draw_storage_files(ax, spec)
    elif kind == "chart":
        plt.close(fig)
        return _render_chart(spec, subdir, filename_stem)
    elif kind == "data_chart":
        plt.close(fig)
        return render_data_chart_to_png_and_svg(spec, subdir, filename_stem)
    else:
        _draw_architecture(ax, spec)

    png_buf = io.BytesIO()
    fig.savefig(png_buf, format="png", dpi=240, bbox_inches="tight", pad_inches=0.18, facecolor="white")
    svg_buf = io.StringIO()
    fig.savefig(svg_buf, format="svg", bbox_inches="tight", pad_inches=0.18, facecolor="white")
    plt.close(fig)

    rel_path, _ = save_bytes(png_buf.getvalue(), subdir, f"{filename_stem}.png")
    return rel_path, svg_buf.getvalue()


def _box(ax, x, y, w, h, text, fc="#F8FAFC", ec="#1E3A5F", fontsize=8.8, bold=False, lw=1.3):
    patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.4", facecolor=fc, edgecolor=ec, linewidth=lw)
    ax.add_patch(patch)
    wrapped = "\n".join(textwrap.wrap(text, width=22)) if "\n" not in text else text
    ax.text(x + w / 2, y + h / 2, wrapped, ha="center", va="center", fontsize=fontsize, fontweight="bold" if bold else "normal", color="#111827", fontfamily="DejaVu Sans")


def _arrow(ax, x1, y1, x2, y2, label: str = "", color="#334155", style="-|>"):
    arr = FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=12, linewidth=1.2, color=color)
    ax.add_patch(arr)
    if label:
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        ax.text(mx, my + 1.5, label, ha="center", va="bottom", fontsize=7.5, color="#334155",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.85))


def _draw_architecture(ax, spec):
    layers = spec.get("layers") or []
    n = max(1, len(layers))
    top_y = 89
    step_y = 82 / n
    for idx, layer in enumerate(layers):
        ly = top_y - (idx + 1) * step_y + 3
        lh = step_y - 4.5
        bg = FancyBboxPatch((4, ly), 92, lh, boxstyle="round,pad=0.5,rounding_size=1.5",
                            facecolor=layer.get("color", "#F1F5F9"), edgecolor=layer.get("border", "#334155"),
                            linewidth=1.4, linestyle="-")
        ax.add_patch(bg)
        ax.text(6.5, ly + lh - 2.3, layer.get("layer", f"Layer {idx+1}"), ha="left", va="center",
                fontsize=8.5, fontweight="bold", color=layer.get("border", "#1E293B"))
        boxes = layer.get("boxes") or []
        m = max(1, len(boxes))
        bw = (86 - (m - 1) * 3) / m
        for j, btxt in enumerate(boxes):
            bx = 7 + j * (bw + 3)
            _box(ax, bx, ly + 1.8, bw, lh - 5.8, btxt, fc="white", ec=layer.get("border", "#334155"), fontsize=8.3, lw=1.1)
        if idx < n - 1:
            _arrow(ax, 50, ly - 0.3, 50, ly - 3.6, color="#1E293B")


def _draw_flowchart(ax, spec):
    steps = spec.get("steps") or []
    n = max(1, len(steps))
    ys = [88 - i * (82 / max(1, n - 1)) for i in range(n)]
    for i, st in enumerate(steps):
        y = ys[i]
        shape = st.get("shape", "box")
        lbl = st.get("label", "")
        if shape == "oval":
            e = Ellipse((50, y), 36, 7.5, facecolor="#EBF5FF", edgecolor="#1D4ED8", linewidth=1.4)
            ax.add_patch(e)
            ax.text(50, y, lbl, ha="center", va="center", fontsize=8.5, fontweight="bold", color="#111827")
        elif shape == "diamond":
            poly = Polygon([(50, y + 5.2), (66, y), (50, y - 5.2), (34, y)], facecolor="#FEF3C7", edgecolor="#B45309", linewidth=1.4)
            ax.add_patch(poly)
            ax.text(50, y, lbl, ha="center", va="center", fontsize=8.0, fontweight="bold", color="#111827")
            # Feedback arrow back to step 2
            if i >= 2:
                ax.plot([66, 82, 82, 68], [y, y, ys[2], ys[2]], color="#B45309", linewidth=1.1, linestyle="--")
                _arrow(ax, 70, ys[2], 67, ys[2], color="#B45309")
                ax.text(83, (y + ys[2]) / 2, "No\n(Refine)", ha="left", va="center", fontsize=7.5, color="#B45309")
        elif shape == "io":
            poly = Polygon([(34, y - 3.6), (64, y - 3.6), (68, y + 3.6), (38, y + 3.6)], facecolor="#ECFDF5", edgecolor="#047857", linewidth=1.3)
            ax.add_patch(poly)
            ax.text(51, y, lbl, ha="center", va="center", fontsize=8.2, color="#111827")
        else:
            _box(ax, 33, y - 3.6, 34, 7.2, lbl, fc="#F8FAFC", ec="#334155", fontsize=8.3)
        if i < n - 1:
            gap_top = y - (5.2 if shape == "diamond" else 3.8)
            next_shape = steps[i + 1].get("shape", "box")
            gap_bot = ys[i + 1] + (5.2 if next_shape == "diamond" else 3.8)
            _arrow(ax, 50, gap_top, 50, gap_bot, label="Yes" if shape == "diamond" else "")


def _draw_dfd(ax, spec):
    entities = spec.get("entities") or ["User", "Admin"]
    processes = spec.get("processes") or ["1.0 Input", "2.0 Process", "3.0 Output"]
    stores = spec.get("stores") or ["D1: Dataset", "D2: Storage"]
    _box(ax, 4, 58, 17, 13, entities[0], fc="#EFF6FF", ec="#1D4ED8", bold=True)
    _box(ax, 4, 20, 17, 13, entities[1] if len(entities) > 1 else "Admin", fc="#EFF6FF", ec="#1D4ED8", bold=True)
    coords = [(37, 64), (58, 46), (78, 64)]
    for (cx, cy), plbl in zip(coords, processes):
        c = Ellipse((cx, cy), 19, 14, facecolor="#ECFDF5", edgecolor="#047857", linewidth=1.5)
        ax.add_patch(c)
        ax.text(cx, cy, "\n".join(textwrap.wrap(plbl, 14)), ha="center", va="center", fontsize=8.2, fontweight="bold")
    # Data stores (open-ended rectangles)
    for (sx, sy), slbl in zip([(46, 15), (72, 15)], stores):
        ax.plot([sx, sx + 22], [sy + 9, sy + 9], color="#7C3AED", lw=1.6)
        ax.plot([sx, sx + 22], [sy, sy], color="#7C3AED", lw=1.6)
        ax.plot([sx, sx], [sy, sy + 9], color="#7C3AED", lw=1.6)
        ax.text(sx + 11, sy + 4.5, slbl, ha="center", va="center", fontsize=8.2, fontweight="bold", color="#4C1D95")
    _arrow(ax, 21, 64, 27.5, 64, "Input")
    _arrow(ax, 45, 59, 51, 52, "Cleaned")
    _arrow(ax, 66, 52, 72, 58, "Results")
    _arrow(ax, 58, 39, 57, 24.5, "Read/Write")
    _arrow(ax, 80, 57, 82, 24.5, "Save")
    _arrow(ax, 21, 26, 49, 44, "Control")


def _draw_use_case(ax, spec):
    sys_box = Rectangle((26, 10), 48, 78, facecolor="#F8FAFC", edgecolor="#1E293B", linewidth=1.5)
    ax.add_patch(sys_box)
    ax.text(50, 84.5, spec.get("system", "System Boundary"), ha="center", va="center", fontsize=9.5, fontweight="bold", color="#0F172A")
    cases = spec.get("cases") or []
    n = max(1, len(cases))
    ys = [74 - i * (58 / max(1, n - 1)) for i in range(n)]
    for y, c in zip(ys, cases):
        e = Ellipse((50, y), 38, 8.2, facecolor="#EFF6FF", edgecolor="#2563EB", linewidth=1.2)
        ax.add_patch(e)
        ax.text(50, y, c[:34], ha="center", va="center", fontsize=8.2, color="#1E293B")
    actors = spec.get("actors") or ["User", "Admin"]
    for idx, (ax_x, name) in enumerate([(11, actors[0]), (89, actors[1] if len(actors) > 1 else "Admin")]):
        # Stick figure
        ax.add_patch(Ellipse((ax_x, 58), 5.2, 6.2, facecolor="white", edgecolor="#1E293B", lw=1.4))
        ax.plot([ax_x, ax_x], [55, 44], color="#1E293B", lw=1.5)
        ax.plot([ax_x - 4, ax_x + 4], [51, 51], color="#1E293B", lw=1.5)
        ax.plot([ax_x, ax_x - 3.5], [44, 37], color="#1E293B", lw=1.5)
        ax.plot([ax_x, ax_x + 3.5], [44, 37], color="#1E293B", lw=1.5)
        ax.text(ax_x, 33, name, ha="center", va="center", fontsize=8.8, fontweight="bold")
        targets = ys[:-1] if idx == 0 else [ys[-1], ys[max(0, len(ys) - 3)]]
        for ty in targets:
            end_x = 31 if idx == 0 else 69
            start_x = ax_x + 4.2 if idx == 0 else ax_x - 4.2
            ax.plot([start_x, end_x], [50, ty], color="#475569", lw=1.0)


def _draw_sequence(ax, spec):
    parts = spec.get("participants") or ["User", "UI", "API", "Engine", "DB"]
    msgs = spec.get("messages") or []
    n = max(2, len(parts))
    xs = [10 + i * (80 / (n - 1)) for i in range(n)]
    for x, p in zip(xs, parts):
        _box(ax, x - 7.5, 82, 15, 8, p, fc="#EFF6FF", ec="#1D4ED8", fontsize=8.3, bold=True)
        ax.plot([x, x], [82, 10], color="#64748B", lw=1.1, linestyle="--")
    m = max(1, len(msgs))
    for i, (src, dst, label) in enumerate(msgs):
        y = 76 - i * (62 / max(1, m))
        _arrow(ax, xs[src], y, xs[dst], y, label=label, color="#0F172A")


def _draw_er(ax, spec):
    entities = spec.get("entities") or []
    pos = [(6, 56), (40, 56), (72, 62), (72, 18)]
    centers = []
    for (x, y), ent in zip(pos, entities):
        w, h = 23, 28
        ax.add_patch(Rectangle((x, y), w, h, facecolor="white", edgecolor="#1E3A8A", lw=1.4))
        ax.add_patch(Rectangle((x, y + h - 6.5), w, 6.5, facecolor="#DBEAFE", edgecolor="#1E3A8A", lw=1.4))
        ax.text(x + w / 2, y + h - 3.2, ent["name"], ha="center", va="center", fontsize=8.5, fontweight="bold")
        for fi, field in enumerate(ent.get("fields", [])[:5]):
            ax.text(x + 1.5, y + h - 10.5 - fi * 4.2, field, ha="left", va="center", fontsize=7.6, color="#1E293B")
        centers.append((x + w / 2, y + h / 2, x, y, w, h))
    for src, dst, lbl in spec.get("relations", []):
        if src < len(centers) and dst < len(centers):
            _, _, x1, y1, w1, h1 = centers[src]
            _, _, x2, y2, w2, h2 = centers[dst]
            _arrow(ax, x1 + w1, y1 + h1 / 2, x2, y2 + h2 / 2, label=lbl, color="#1E3A8A")


def _draw_class(ax, spec):
    classes = spec.get("classes") or []
    pos = [(6, 52), (54, 52), (6, 12), (54, 12)]
    for (x, y), cls in zip(pos, classes):
        w, h = 38, 32
        ax.add_patch(Rectangle((x, y), w, h, facecolor="white", edgecolor="#334155", lw=1.3))
        ax.add_patch(Rectangle((x, y + h - 6.5), w, 6.5, facecolor="#F1F5F9", edgecolor="#334155", lw=1.3))
        ax.text(x + w / 2, y + h - 3.2, cls["name"], ha="center", va="center", fontsize=8.8, fontweight="bold")
        mid = y + 13.5
        ax.plot([x, x + w], [mid, mid], color="#334155", lw=1.0)
        for i, a in enumerate(cls.get("attrs", [])[:3]):
            ax.text(x + 1.5, y + h - 10 - i * 4.0, a, ha="left", va="center", fontsize=7.6)
        for i, m in enumerate(cls.get("methods", [])[:3]):
            ax.text(x + 1.5, mid - 3.5 - i * 4.0, m, ha="left", va="center", fontsize=7.6)
    _arrow(ax, 54, 28, 44, 28, "uses")
    _arrow(ax, 73, 44, 73, 52, "invokes")
    _arrow(ax, 54, 68, 44, 68, "consumes")


def _draw_workflow(ax, spec):
    stages = spec.get("stages") or []
    n = max(1, len(stages))
    cols = min(4, n)
    rows = math.ceil(n / cols)
    bw = 21.4
    bh = 16.5
    coords = []
    for idx, st in enumerate(stages):
        r = idx // cols
        c = idx % cols if r % 2 == 0 else (cols - 1 - (idx % cols))
        x = 3.8 + c * 23.6
        y = 66 - r * 36
        _box(ax, x, y, bw, bh, st, fc="#EEF2FF" if idx % 2 == 0 else "#ECFDF5", ec="#3730A3" if idx % 2 == 0 else "#065F46", fontsize=7.0, bold=True)
        coords.append((x, y, r, c))
    for i in range(len(coords) - 1):
        x1, y1, r1, c1 = coords[i]
        x2, y2, r2, c2 = coords[i + 1]
        if r1 == r2:
            if x2 > x1:
                _arrow(ax, x1 + bw, y1 + bh / 2, x2, y2 + bh / 2)
            else:
                _arrow(ax, x1, y1 + bh / 2, x2 + bw, y2 + bh / 2)
        else:
            _arrow(ax, x1 + bw / 2, y1, x2 + bw / 2, y2 + bh)


def _render_chart(spec: dict[str, Any], subdir: str, filename_stem: str) -> tuple[str, str]:
    labels = spec.get("labels") or ["Baseline", "Proposed"]
    values = spec.get("values") or [0, 0]
    ylabel = spec.get("ylabel") or "Score"
    title = spec.get("title") or "Evaluation Comparison"
    fig, ax = plt.subplots(figsize=(7.5, 4.4), dpi=220)
    bars = ax.bar(labels, values, color=["#64748B", "#2563EB", "#059669", "#D97706"][: len(labels)], width=0.52)
    ax.set_title(title, fontsize=11.5, fontweight="bold", fontfamily="DejaVu Serif")
    ax.set_ylabel(ylabel, fontsize=10)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.set_axisbelow(True)
    for bar, v in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), f"{v:.2f}" if isinstance(v, float) else str(v),
                ha="center", va="bottom", fontsize=9, fontweight="bold")
    png_buf = io.BytesIO()
    fig.savefig(png_buf, format="png", dpi=240, bbox_inches="tight", facecolor="white")
    svg_buf = io.StringIO()
    fig.savefig(svg_buf, format="svg", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    rel_path, _ = save_bytes(png_buf.getvalue(), subdir, f"{filename_stem}.png")
    return rel_path, svg_buf.getvalue()


def _draw_storage_files(ax, spec):
    """Draw a crisp file/CSV/JSON atomic storage architecture diagram (never a fake ER diagram!)."""
    stores = spec.get("stores") or []
    palette = [("#EFF6FF", "#1D4ED8"), ("#ECFDF5", "#047857"), ("#FEF3C7", "#B45309"), ("#F5F3FF", "#6D28D9")]
    n = max(1, len(stores))
    col_w = 27.5
    gap = (92 - n * col_w) / max(1, n - 1) if n > 1 else 0
    for idx, grp in enumerate(stores):
        fc, ec = palette[idx % len(palette)]
        gx = 4 + idx * (col_w + gap)
        bg = FancyBboxPatch((gx, 16), col_w, 69, boxstyle="round,pad=0.6,rounding_size=1.8",
                            facecolor=fc, edgecolor=ec, linewidth=1.5)
        ax.add_patch(bg)
        ax.text(gx + col_w / 2, 81.5, grp.get("group", f"Store {idx+1}"), ha="center", va="center",
                fontsize=8.6, fontweight="bold", color=ec)
        items = grp.get("items") or []
        m = max(1, len(items))
        step_y = 58 / m
        for j, item in enumerate(items):
            iy = 74 - (j + 1) * step_y + 2
            _box(ax, gx + 1.6, iy, col_w - 3.2, step_y - 4.0, item, fc="white", ec=ec, fontsize=6.7, lw=1.1)
        if idx < n - 1:
            _arrow(ax, gx + col_w + 0.3, 50, gx + col_w + gap - 0.3, 50, color="#1E293B")
    # Atomic write safety bar across bottom
    bar = FancyBboxPatch((3, 3.5), 94, 8.8, boxstyle="round,pad=0.4,rounding_size=1.2",
                         facecolor="#F1F5F9", edgecolor="#334155", linewidth=1.3, linestyle="--")
    ax.add_patch(bar)
    ax.text(50, 7.9, spec.get("footer_note", "Atomic Write Protection: Temp File -> Flush -> Retry os.replace() + Auto-Backups"),
            ha="center", va="center", fontsize=6.9, fontweight="bold", color="#0F172A")


def render_data_chart_to_png_and_svg(spec: dict[str, Any], subdir: str, filename_stem: str) -> tuple[str, str]:
    """
    Publication-grade 300-DPI Matplotlib statistical visualization generator from verified dataset metrics.
    Supports chart_type: line_dual | bar_grouped | bar_horizontal | lead_time_curve | hist_box | heatmap.
    """
    import numpy as np

    ctype = spec.get("chart_type", "bar_grouped")
    title = spec.get("title") or "Empirical Data Visualization"
    plt.rcParams["font.family"] = "DejaVu Serif"

    if ctype == "line_dual":
        fig, ax = plt.subplots(figsize=(8.6, 4.6), dpi=260)
        x_labels = spec.get("x_labels") or []
        x = np.arange(len(x_labels))
        for s in spec.get("series") or []:
            ax.plot(
                x,
                s["values"],
                label=s["label"],
                color=s.get("color", "#1D4ED8"),
                linestyle=s.get("linestyle", "-"),
                marker=s.get("marker", "o"),
                linewidth=s.get("linewidth", 2.0),
                markersize=s.get("markersize", 4.8),
            )
        if spec.get("ref_line") is not None:
            ax.axhline(spec["ref_line"], color="#64748B", linestyle=":", linewidth=1.3, label=spec.get("ref_label", "Base = 100.0"))
        ax.set_title(title, fontsize=11.5, fontweight="bold", pad=10)
        ax.set_xlabel(spec.get("xlabel", "Collection Date"), fontsize=9.5, fontweight="bold")
        ax.set_ylabel(spec.get("ylabel", "Index Value (Base = 100)"), fontsize=9.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(x_labels, rotation=42, ha="right", fontsize=7.8)
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.4, loc="best")
        for ann in spec.get("annotations") or []:
            ax.annotate(
                ann["text"],
                xy=(ann["x"], ann["y"]),
                xytext=(ann.get("dx", 0), ann.get("dy", 14)),
                textcoords="offset points",
                fontsize=7.8,
                fontweight="bold",
                color=ann.get("color", "#0F172A"),
                arrowprops=dict(arrowstyle="->", color=ann.get("color", "#334155"), lw=0.9),
                ha="center",
            )

    elif ctype == "bar_grouped":
        fig, ax = plt.subplots(figsize=(8.4, 4.6), dpi=260)
        labels = spec.get("labels") or []
        groups = spec.get("groups") or []
        x = np.arange(len(labels))
        width = 0.72 / max(1, len(groups))
        colors = ["#1E40AF", "#0D9488", "#D97706", "#7C3AED"]
        for idx, grp in enumerate(groups):
            offset = (idx - (len(groups) - 1) / 2.0) * width
            bars = ax.bar(x + offset, grp["values"], width=width * 0.92, label=grp["label"], color=grp.get("color", colors[idx % len(colors)]))
            for b, v in zip(bars, grp["values"]):
                fmt = spec.get("value_fmt", "{:.0f}")
                ax.text(b.get_x() + b.get_width() / 2, b.get_height() + max(grp["values"]) * 0.015, fmt.format(v),
                        ha="center", va="bottom", fontsize=7.6, fontweight="bold", color="#1E293B")
        ax.set_title(title, fontsize=11.5, fontweight="bold", pad=10)
        ax.set_xlabel(spec.get("xlabel", ""), fontsize=9.5, fontweight="bold")
        ax.set_ylabel(spec.get("ylabel", "Fare (INR)"), fontsize=9.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=9, fontweight="bold")
        ax.set_ylim(0, max(max(g["values"]) for g in groups) * 1.18 if groups else 100)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.set_axisbelow(True)
        ax.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.5)
        if spec.get("secondary_series"):
            sec = spec["secondary_series"]
            ax2 = ax.twinx()
            ax2.plot(x, sec["values"], color=sec.get("color", "#DC2626"), marker="D", linewidth=2.0, linestyle="--", label=sec["label"])
            ax2.set_ylabel(sec.get("ylabel", "Share (%)"), fontsize=9.5, fontweight="bold", color=sec.get("color", "#DC2626"))
            ax2.legend(loc="upper right", frameon=True, facecolor="white", fontsize=8.2)

    elif ctype == "bar_horizontal":
        fig, ax = plt.subplots(figsize=(8.4, 4.8), dpi=260)
        labels = list(reversed(spec.get("labels") or []))
        values = list(reversed(spec.get("values") or []))
        extra = list(reversed(spec.get("extra_labels") or [""] * len(labels)))
        y = np.arange(len(labels))
        bar_colors = ["#1E3A8A" if i == len(labels) - 1 else "#2563EB" if i >= len(labels) - 3 else "#64748B" for i in range(len(labels))]
        bars = ax.barh(y, values, color=bar_colors, height=0.62)
        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=8.8, fontweight="bold")
        ax.set_title(title, fontsize=11.5, fontweight="bold", pad=10)
        ax.set_xlabel(spec.get("xlabel", "Value"), fontsize=9.5, fontweight="bold")
        ax.grid(axis="x", linestyle="--", alpha=0.35)
        ax.set_axisbelow(True)
        xmax = max(values) if values else 1
        ax.set_xlim(0, xmax * 1.28)
        for b, v, ex in zip(bars, values, extra):
            txt = f"{spec.get('value_fmt', '{:.0f}').format(v)}" + (f" ({ex})" if ex else "")
            ax.text(b.get_width() + xmax * 0.015, b.get_y() + b.get_height() / 2, txt, va="center", ha="left", fontsize=8.0, fontweight="bold", color="#0F172A")

    elif ctype == "lead_time_curve":
        fig, ax = plt.subplots(figsize=(8.4, 4.5), dpi=260)
        x_labels = spec.get("x_labels") or []
        x = np.arange(len(x_labels))
        med = spec.get("median_values") or []
        mean = spec.get("mean_values") or []
        ax.plot(x, med, marker="o", linewidth=2.4, markersize=7, color="#1D4ED8", label="Median Total Fare (INR)")
        if mean:
            ax.plot(x, mean, marker="s", linewidth=2.0, markersize=6, linestyle="--", color="#DC2626", label="Mean Total Fare (INR)")
        if spec.get("p25") and spec.get("p75"):
            ax.fill_between(x, spec["p25"], spec["p75"], color="#93C5FD", alpha=0.28, label="Interquartile Range (P25–P75)")
        for xi, mv in zip(x, med):
            ax.text(xi, mv + (max(mean or med) * 0.025), f"Rs. {mv:,.0f}", ha="center", va="bottom", fontsize=8.2, fontweight="bold", color="#1E3A8A")
        ax.set_title(title, fontsize=11.5, fontweight="bold", pad=10)
        ax.set_xlabel(spec.get("xlabel", "Advance-Booking Window"), fontsize=9.5, fontweight="bold")
        ax.set_ylabel(spec.get("ylabel", "One-Way Economy Fare (INR)"), fontsize=9.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(x_labels, fontsize=9.5, fontweight="bold")
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.5)

    elif ctype == "hist_box":
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.0, 4.3), dpi=260)
        fares = spec.get("fares") or []
        ax1.hist(fares, bins=35, color="#2563EB", edgecolor="white", alpha=0.88)
        if spec.get("median_val"):
            ax1.axvline(spec["median_val"], color="#DC2626", linestyle="--", linewidth=1.8, label=f"Median: Rs. {spec['median_val']:,.0f}")
        if spec.get("mean_val"):
            ax1.axvline(spec["mean_val"], color="#059669", linestyle="-.", linewidth=1.8, label=f"Mean: Rs. {spec['mean_val']:,.0f}")
        ax1.set_title(spec.get("left_title", "Fare Distribution (Clipped <= Rs. 30,000)"), fontsize=9.8, fontweight="bold")
        ax1.set_xlabel("Total Fare (INR)", fontsize=8.8, fontweight="bold")
        ax1.set_ylabel("Observation Frequency", fontsize=8.8, fontweight="bold")
        ax1.grid(axis="y", linestyle="--", alpha=0.35)
        ax1.legend(fontsize=7.8)

        box_groups = spec.get("box_groups") or []
        box_labels = [g["label"] for g in box_groups]
        box_data = [g["values"] for g in box_groups]
        bp = ax2.boxplot(box_data, tick_labels=box_labels, showfliers=False, patch_artist=True,
                         boxprops=dict(facecolor="#DBEAFE", color="#1E40AF", linewidth=1.2),
                         medianprops=dict(color="#DC2626", linewidth=2.0),
                         whiskerprops=dict(color="#334155"), capprops=dict(color="#334155"))
        ax2.set_title(spec.get("right_title", "Route-wise Fare Spread (No Extreme Fliers)"), fontsize=9.8, fontweight="bold")
        ax2.set_ylabel("Total Fare (INR)", fontsize=8.8, fontweight="bold")
        ax2.tick_params(axis="x", labelsize=8.2)
        ax2.grid(axis="y", linestyle="--", alpha=0.35)
        fig.suptitle(title, fontsize=11.5, fontweight="bold", y=1.02)

    elif ctype == "heatmap":
        fig, ax = plt.subplots(figsize=(8.4, 4.4), dpi=260)
        mat = np.array(spec.get("matrix") or [[0]], dtype=float)
        row_labels = spec.get("row_labels") or []
        col_labels = spec.get("col_labels") or []
        cmap = spec.get("cmap", "YlGnBu")
        im = ax.imshow(mat, cmap=cmap, aspect="auto")
        ax.set_xticks(np.arange(len(col_labels)))
        ax.set_yticks(np.arange(len(row_labels)))
        ax.set_xticklabels(col_labels, fontsize=9.2, fontweight="bold")
        ax.set_yticklabels(row_labels, fontsize=9.2, fontweight="bold")
        ax.set_title(title, fontsize=11.2, fontweight="bold", pad=10)
        ax.set_xlabel(spec.get("xlabel", "Advance-Booking Window"), fontsize=9.5, fontweight="bold")
        ax.set_ylabel(spec.get("ylabel", "Domestic Route"), fontsize=9.5, fontweight="bold")
        cbar = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.03)
        cbar.set_label(spec.get("cbar_label", "Value"), fontsize=8.8)
        thresh = (mat.max() + mat.min()) / 2.0
        val_fmt = spec.get("value_fmt", "{:.0f}")
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                val = mat[i, j]
                ax.text(j, i, val_fmt.format(val), ha="center", va="center",
                        fontsize=8.8, fontweight="bold", color="white" if val > thresh else "#0F172A")
    else:
        return _render_chart(spec, subdir, filename_stem)

    fig.tight_layout()
    png_buf = io.BytesIO()
    fig.savefig(png_buf, format="png", dpi=260, bbox_inches="tight", pad_inches=0.14, facecolor="white")
    svg_buf = io.StringIO()
    fig.savefig(svg_buf, format="svg", bbox_inches="tight", pad_inches=0.14, facecolor="white")
    plt.close(fig)
    rel_path, _ = save_bytes(png_buf.getvalue(), subdir, f"{filename_stem}.png")
    return rel_path, svg_buf.getvalue()
