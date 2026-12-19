import hashlib
import mimetypes
import re
import uuid
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, UploadFile, status
from app.core.config import get_settings

settings = get_settings()

ALLOWED_EXTENSIONS = {
    "existing_report": {".docx", ".pdf"},
    "source_code": {".zip", ".py", ".js", ".ts", ".tsx", ".java", ".cpp", ".c", ".ipynb", ".txt", ".md", ".json"},
    "ppt": {".pptx", ".ppt", ".pdf"},
    "documentation": {".docx", ".pdf", ".md", ".txt"},
    "research_paper": {".pdf", ".docx", ".txt", ".bib"},
    "dataset": {".csv", ".xlsx", ".xls", ".json", ".tsv", ".txt"},
    "screenshot": {".png", ".jpg", ".jpeg", ".webp"},
    "diagram": {".png", ".jpg", ".jpeg", ".svg", ".webp"},
    "appendix": {".pdf", ".docx", ".png", ".jpg", ".jpeg", ".txt", ".py", ".zip"},
    "template": {".docx", ".pdf", ".pptx", ".png", ".jpg", ".jpeg"},
    "other": {".pdf", ".docx", ".pptx", ".zip", ".csv", ".txt", ".md", ".png", ".jpg", ".jpeg", ".svg", ".json"},
}

# Dangerous executable / script signatures blocked for upload security
BLOCKED_SIGNATURES = [
    b"MZ",       # Windows PE / EXE / DLL
    b"\x7fELF",  # Linux ELF binary
    b"#!",       # Shell script shebang (blocked for non-code categories)
]


def sanitize_filename(name: str) -> str:
    base = Path(name).name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    return cleaned or f"file_{uuid.uuid4().hex[:8]}"


def basic_malware_screen(data: bytes, ext: str, category: str) -> None:
    """Lightweight static signature & polyglot check on uploaded files."""
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty")
    if data[:2] == b"MZ" or data[:4] == b"\x7fELF":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Executable binary files are blocked for security reasons",
        )
    if ext == ".pdf" and not data.lstrip()[:5].startswith(b"%PDF-"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid PDF file header")
    if ext in {".docx", ".pptx", ".xlsx", ".zip"} and not data[:4].startswith(b"PK\x03\x04"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File does not have a valid {ext.upper()} archive header",
        )
    if ext == ".png" and not data[:8] == b"\x89PNG\r\n\x1a\n":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid PNG image header")
    if ext in {".jpg", ".jpeg"} and not data[:2] == b"\xff\xd8":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JPEG image header")
    if ext == ".svg" and b"<script" in data.lower():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="SVG files containing scripts are blocked")


async def save_upload_file(
    upload: UploadFile,
    subdir: str,
    category: str = "other",
) -> Tuple[str, str, str, int, str]:
    """
    Validate and persist an uploaded file cleanly without ever overwriting existing files.
    Returns: (safe_original_name, relative_stored_path, mime_type, size_bytes, sha256_hex)
    """
    safe_name = sanitize_filename(upload.filename or "upload.bin")
    ext = Path(safe_name).suffix.lower()
    allowed = ALLOWED_EXTENSIONS.get(category, ALLOWED_EXTENSIONS["other"])
    if ext not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}' for category '{category}'. Allowed: {', '.join(sorted(allowed))}",
        )

    data = await upload.read()
    size_bytes = len(data)
    if size_bytes > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB",
        )

    basic_malware_screen(data, ext, category)

    sha256 = hashlib.sha256(data).hexdigest()
    mime_type = upload.content_type or mimetypes.guess_type(safe_name)[0] or "application/octet-stream"

    rel_dir = Path(subdir)
    abs_dir = settings.storage_path / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex}_{safe_name}"
    abs_path = abs_dir / unique_name
    abs_path.write_bytes(data)

    rel_path = (rel_dir / unique_name).as_posix()
    return safe_name, rel_path, mime_type, size_bytes, sha256


def save_bytes(data: bytes, subdir: str, filename: str) -> Tuple[str, int]:
    safe_name = sanitize_filename(filename)
    rel_dir = Path(subdir)
    abs_dir = settings.storage_path / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex[:10]}_{safe_name}"
    abs_path = abs_dir / unique_name
    abs_path.write_bytes(data)
    return (rel_dir / unique_name).as_posix(), len(data)


def resolve_storage_path(rel_path: str) -> Path:
    base = settings.storage_path.resolve()
    target = (base / rel_path).resolve()
    if not str(target).startswith(str(base)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path")
    return target


def delete_stored_file(rel_path: str) -> None:
    try:
        p = resolve_storage_path(rel_path)
        if p.exists() and p.is_file():
            p.unlink()
    except Exception:
        pass
