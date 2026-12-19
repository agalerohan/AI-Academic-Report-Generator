import ast
import csv
import io
import json
import re
import statistics
import zipfile
from pathlib import Path
from typing import Any

from app.core.storage import resolve_storage_path

CODE_EXT_LANG = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "React (JSX)",
    ".ts": "TypeScript",
    ".tsx": "React (TypeScript)",
    ".java": "Java",
    ".cpp": "C++",
    ".c": "C",
    ".cs": "C#",
    ".go": "Go",
    ".rs": "Rust",
    ".sql": "SQL",
    ".html": "HTML5",
    ".css": "CSS3",
    ".ipynb": "Jupyter Notebook",
    ".bat": "Windows Batch",
    ".sh": "Shell Script",
}

KNOWN_LIBS = [
    "fastapi", "flask", "django", "react", "vite", "tailwindcss", "next", "express",
    "pytorch", "torch", "tensorflow", "keras", "scikit-learn", "sklearn", "xgboost",
    "lightgbm", "catboost", "pandas", "numpy", "opencv", "cv2", "matplotlib", "seaborn",
    "transformers", "langchain", "sqlalchemy", "postgresql", "psycopg2", "mongodb", "pymongo",
    "streamlit", "gradio", "ultralytics", "yolo", "spacy", "nltk", "scipy", "pillow",
    "requests", "httpx", "serpapi", "chart.js", "dotenv", "tzdata", "unittest", "pytest",
]

SECRET_FILE_PATTERNS = re.compile(
    r"(^|/)\.env($|\.(?!example|sample|template))|(^|/)secrets?\.(json|ya?ml|ini|txt|toml)$|(^|/)credentials?\.(json|ya?ml|ini|txt)$|id_rsa|\.pem$|\.key$|\.p12$|\.pfx$",
    re.IGNORECASE,
)

SECRET_ASSIGNMENT_PATTERNS = [
    (re.compile(r'(?i)(\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|password|passwd|pwd|private[_-]?key|client[_-]?secret|serpapi[_-]?key|openai[_-]?key|gemini[_-]?key|bearer)\b\s*[:=]\s*["\'])([^"\'\n]{6,})(["\'])'), r"\1[REDACTED_SECRET]\3"),
    (re.compile(r"(?i)(\b(?:SERPAPI_API_KEY|OPENAI_API_KEY|GEMINI_API_KEY|SECRET_KEY|DATABASE_URL|SMTP_PASSWORD)\s*=\s*)([^\s#\n]{6,})"), r"\1[REDACTED_SECRET]"),
    (re.compile(r"(?i)(Bearer\s+)([A-Za-z0-9\-_\.=]{16,})"), r"\1[REDACTED_TOKEN]"),
    (re.compile(r"\b(sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z\-_]{25,}|ghp_[A-Za-z0-9]{20,})\b"), "[REDACTED_CREDENTIAL]"),
]


def redact_secrets(text: str) -> str:
    """Strip API keys, tokens, passwords, and credentials before storing or embedding source code."""
    out = text or ""
    for pat, repl in SECRET_ASSIGNMENT_PATTERNS:
        out = pat.sub(repl, out)
    return out


def has_exposed_secrets(text: str) -> bool:
    """Detect whether text contains unredacted secret assignments or key tokens."""
    if not text:
        return False
    for pat, _ in SECRET_ASSIGNMENT_PATTERNS:
        for m in pat.finditer(text):
            snippet = m.group(0)
            if "REDACTED" not in snippet and "your_" not in snippet.lower() and "example" not in snippet.lower():
                return True
    return False


def _extract_python_ast_summary(code: str) -> dict[str, Any]:
    try:
        tree = ast.parse(code)
    except Exception:
        return {"functions": [], "classes": [], "routes": [], "docstring": ""}
    funcs = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)][:30]
    classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef)][:15]
    doc = (ast.get_docstring(tree) or "").strip().splitlines()[0][:180] if ast.get_docstring(tree) else ""
    routes = re.findall(r"@(?:app|router)\.(?:route|get|post|put|delete|patch)\(([^)]+)\)", code)[:40]
    return {"functions": funcs, "classes": classes, "routes": routes, "docstring": doc}


def inspect_uploaded_file(rel_path: str, original_filename: str, category: str) -> dict[str, Any]:
    """
    Inspect a supporting project file (ZIP source code, PPTX, CSV dataset, DOCX, PDF, image)
    and return structured implementation evidence for AI project understanding, report generation,
    and secret-redacted Appendix I source-code listing.
    """
    abs_path = resolve_storage_path(rel_path)
    ext = Path(original_filename).suffix.lower()
    summary: dict[str, Any] = {
        "filename": original_filename,
        "category": category,
        "extension": ext,
        "languages": [],
        "libraries": [],
        "modules": [],
        "dataset_info": None,
        "text_excerpt": "",
        "code_entries": [],
        "uses_relational_db": False,
    }

    if SECRET_FILE_PATTERNS.search(original_filename):
        summary["inspection_note"] = "Skipped secret/credential file for security."
        return summary

    try:
        if ext == ".zip":
            summary.update(_inspect_source_zip(abs_path))
        elif ext in CODE_EXT_LANG:
            text = redact_secrets(abs_path.read_text(encoding="utf-8", errors="ignore"))
            summary["languages"] = [CODE_EXT_LANG[ext]]
            summary["libraries"] = _detect_libraries(text)
            summary["modules"] = [Path(original_filename).stem]
            summary["text_excerpt"] = text[:1600]
            ast_info = _extract_python_ast_summary(text) if ext == ".py" else {}
            summary["uses_relational_db"] = bool(re.search(r"\b(sqlite3|sqlalchemy|psycopg2|pymysql|CREATE TABLE)\b", text, re.I))
            summary["code_entries"] = [{
                "path": original_filename,
                "filename": Path(original_filename).name,
                "language": CODE_EXT_LANG[ext],
                "lines": len(text.splitlines()),
                "purpose": ast_info.get("docstring") or f"{CODE_EXT_LANG[ext]} implementation module",
                "functions": ast_info.get("functions", []),
                "classes": ast_info.get("classes", []),
                "routes": ast_info.get("routes", []),
                "sanitized_code": text[:12000],
            }]
        elif ext == ".csv":
            summary["dataset_info"] = _inspect_csv(abs_path)
        elif ext == ".json":
            raw = redact_secrets(abs_path.read_text(encoding="utf-8", errors="ignore")[:12000])
            summary["libraries"] = _detect_libraries(raw)
            summary["text_excerpt"] = raw[:1800]
        elif ext == ".pptx":
            summary.update(_inspect_pptx_text(abs_path))
        elif ext == ".docx":
            summary.update(_inspect_docx_text(abs_path))
        elif ext == ".pdf":
            summary.update(_inspect_pdf_text(abs_path))
        elif ext in {".txt", ".md"}:
            text = redact_secrets(abs_path.read_text(encoding="utf-8", errors="ignore"))
            summary["libraries"] = _detect_libraries(text)
            summary["text_excerpt"] = text[:2400]
        elif ext in {".png", ".jpg", ".jpeg", ".webp"}:
            from PIL import Image
            with Image.open(abs_path) as img:
                summary["image_dimensions"] = {"width": img.width, "height": img.height, "mode": img.mode}
    except Exception as exc:
        summary["inspection_note"] = f"Partial inspection: {exc}"

    return summary


def _detect_libraries(text: str) -> list[str]:
    low = text.lower()
    found = []
    for lib in KNOWN_LIBS:
        if re.search(rf"\b{re.escape(lib)}\b", low):
            found.append(lib)
    return sorted(set(found))


def _inspect_source_zip(path: Path) -> dict[str, Any]:
    langs: set[str] = set()
    libs: set[str] = set()
    modules: list[str] = []
    file_list: list[str] = []
    excerpts: list[str] = []
    code_entries: list[dict[str, Any]] = []
    uses_sql = False

    with zipfile.ZipFile(path) as z:
        for info in z.infolist()[:500]:
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            if any(skip in name for skip in ("node_modules/", ".git/", "__pycache__/", ".venv/", "venv/", "dist/", "build/", "backups/")):
                continue
            if SECRET_FILE_PATTERNS.search(name):
                continue
            file_list.append(name)
            ext = Path(name).suffix.lower()
            if ext in CODE_EXT_LANG:
                langs.add(CODE_EXT_LANG[ext])
                if len(modules) < 40:
                    modules.append(Path(name).name)
            if info.file_size < 180_000 and (
                ext in CODE_EXT_LANG
                or ext in {".md", ".txt", ".json"}
                or Path(name).name.lower() in {"requirements.txt", "package.json", "readme.md"}
            ):
                content = redact_secrets(z.read(name).decode("utf-8", errors="ignore"))
                libs.update(_detect_libraries(content))
                if ext in {".py", ".sql", ".js", ".ts"} and re.search(r"\b(sqlite3|sqlalchemy|psycopg2|CREATE TABLE)\b", content, re.I):
                    uses_sql = True
                if Path(name).name.lower() in {"readme.md", "requirements.txt", "package.json"} or len(excerpts) < 5:
                    excerpts.append(f"[{name}]\n{content[:700]}")
                if ext in CODE_EXT_LANG and len(code_entries) < 20:
                    ast_info = _extract_python_ast_summary(content) if ext == ".py" else {}
                    code_entries.append({
                        "path": name,
                        "filename": Path(name).name,
                        "language": CODE_EXT_LANG[ext],
                        "lines": len(content.splitlines()),
                        "purpose": ast_info.get("docstring") or f"{CODE_EXT_LANG[ext]} source module ({Path(name).name})",
                        "functions": ast_info.get("functions", []),
                        "classes": ast_info.get("classes", []),
                        "routes": ast_info.get("routes", []),
                        "sanitized_code": content[:9500],
                    })

    return {
        "file_count": len(file_list),
        "sample_files": file_list[:40],
        "languages": sorted(langs),
        "libraries": sorted(libs),
        "modules": modules[:30],
        "text_excerpt": "\n\n".join(excerpts)[:3000],
        "code_entries": code_entries,
        "uses_relational_db": uses_sql,
    }


def _inspect_csv(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    reader = csv.reader(io.StringIO(raw))
    rows = []
    for idx, row in enumerate(reader):
        rows.append(row)
        if idx >= 5000:
            break
    headers = rows[0] if rows else []
    data_rows = rows[1:] if len(rows) > 1 else []
    total_lines = max(0, raw.count("\n") - 1)

    numeric_stats: dict[str, dict[str, float]] = {}
    for ci, col in enumerate(headers[:20]):
        vals = []
        for r in data_rows:
            if ci < len(r):
                try:
                    vals.append(float(r[ci]))
                except Exception:
                    pass
        if len(vals) >= 2:
            numeric_stats[col] = {
                "count": len(vals),
                "mean": round(statistics.mean(vals), 2),
                "median": round(statistics.median(vals), 2),
                "min": round(min(vals), 2),
                "max": round(max(vals), 2),
            }

    return {
        "columns": headers[:40],
        "column_count": len(headers),
        "approx_rows": total_lines or len(data_rows),
        "sample_rows": data_rows[:5],
        "numeric_stats": numeric_stats,
    }


def _inspect_pptx_text(path: Path) -> dict[str, Any]:
    from pptx import Presentation
    prs = Presentation(str(path))
    slides = []
    for idx, slide in enumerate(prs.slides, 1):
        texts = [sh.text.strip() for sh in slide.shapes if getattr(sh, "has_text_frame", False) and sh.text.strip()]
        if texts:
            slides.append(f"Slide {idx}: " + " | ".join(texts[:6]))
    full = "\n".join(slides)
    return {
        "slide_count": len(prs.slides),
        "libraries": _detect_libraries(full),
        "text_excerpt": full[:3000],
    }


def _inspect_docx_text(path: Path) -> dict[str, Any]:
    from docx import Document
    doc = Document(str(path))
    paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    full = "\n".join(paras[:80])
    return {
        "paragraph_count": len(paras),
        "table_count": len(doc.tables),
        "libraries": _detect_libraries(full),
        "text_excerpt": full[:3000],
    }


def _inspect_pdf_text(path: Path) -> dict[str, Any]:
    import pymupdf as fitz
    doc = fitz.open(str(path))
    pages_txt = []
    for i in range(min(len(doc), 20)):
        pages_txt.append(doc[i].get_text("text").strip())
    full = "\n".join(pages_txt)
    doc.close()
    return {
        "page_count": len(pages_txt),
        "libraries": _detect_libraries(full),
        "text_excerpt": full[:3000],
    }
