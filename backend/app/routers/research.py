from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import ReportReference, User
from app.routers.reports import _get_owned_report
from app.schemas.schemas import ReferenceCreateRequest, ReferenceSearchRequest
from app.services.research_service import (
    format_all_styles,
    search_academic_literature,
    verify_reference_entry,
)

router = APIRouter(prefix="/research", tags=["AI Research & Reference Engine"])


@router.post("/search")
def search_literature(payload: ReferenceSearchRequest, user: User = Depends(get_current_user)):
    """Search genuine peer-reviewed publications via OpenAlex, Crossref, and arXiv (never fabricates papers)."""
    results = search_academic_literature(payload.query, limit=payload.limit, year_from=payload.year_from)
    return {"query": payload.query, "count": len(results), "results": results}


@router.post("/reports/{report_id}/references", status_code=status.HTTP_201_CREATED)
def add_reference(
    report_id: str,
    payload: ReferenceCreateRequest,
    verify_online: bool = True,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    report = _get_owned_report(db, report_id, user)
    data = payload.model_dump()
    if verify_online:
        data = verify_reference_entry(data)
    max_key = max((r.citation_key for r in report.references), default=0)
    next_key = max_key + 1
    styles = format_all_styles(data, next_key)
    ref = ReportReference(
        report_id=report.id,
        citation_key=next_key,
        authors=data.get("authors", ""),
        title=data.get("title", ""),
        venue=data.get("venue", ""),
        publisher=data.get("publisher", ""),
        year=data.get("year", ""),
        volume=data.get("volume", ""),
        issue=data.get("issue", ""),
        pages=data.get("pages", ""),
        doi=data.get("doi", ""),
        url=data.get("url", ""),
        source_db=data.get("source_db", "manual"),
        verification_status=data.get("verification_status", "needs_manual_verification"),
        verification_notes=data.get("verification_notes", ""),
        abstract_snippet=data.get("abstract_snippet", ""),
        **styles,
    )
    db.add(ref)
    db.commit()
    db.refresh(ref)
    return {
        "id": ref.id,
        "citation_key": ref.citation_key,
        "title": ref.title,
        "doi": ref.doi,
        "verification_status": ref.verification_status,
        "formatted_ieee": ref.formatted_ieee,
        "formatted_custom": ref.formatted_custom,
        "formatted_apa": ref.formatted_apa,
    }


@router.put("/reports/{report_id}/references/{ref_id}")
def update_reference(
    report_id: str,
    ref_id: str,
    payload: ReferenceCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    report = _get_owned_report(db, report_id, user)
    ref = db.query(ReportReference).filter(ReportReference.id == ref_id, ReportReference.report_id == report.id).first()
    if not ref:
        raise HTTPException(status_code=404, detail="Reference not found")
    data = payload.model_dump()
    for k, v in data.items():
        setattr(ref, k, v)
    styles = format_all_styles(data, ref.citation_key)
    ref.formatted_ieee = styles["formatted_ieee"]
    ref.formatted_custom = styles["formatted_custom"]
    ref.formatted_apa = styles["formatted_apa"]
    db.commit()
    return {"id": ref.id, "formatted_ieee": ref.formatted_ieee}


@router.post("/reports/{report_id}/references/verify-all")
def verify_all_references(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    refs = db.query(ReportReference).filter(ReportReference.report_id == report.id).order_by(ReportReference.citation_key).all()
    verified_count = 0
    for ref in refs:
        raw = {
            "authors": ref.authors, "title": ref.title, "venue": ref.venue,
            "publisher": ref.publisher, "year": ref.year, "volume": ref.volume,
            "issue": ref.issue, "pages": ref.pages, "doi": ref.doi, "url": ref.url,
        }
        res = verify_reference_entry(raw)
        ref.doi = res.get("doi", ref.doi)
        ref.venue = res.get("venue", ref.venue)
        ref.publisher = res.get("publisher", ref.publisher)
        ref.year = res.get("year", ref.year)
        ref.volume = res.get("volume", ref.volume)
        ref.pages = res.get("pages", ref.pages)
        ref.url = res.get("url", ref.url)
        ref.source_db = res.get("source_db", ref.source_db)
        ref.verification_status = res.get("verification_status", "needs_manual_verification")
        ref.verification_notes = res.get("verification_notes", "")
        styles = format_all_styles(res, ref.citation_key)
        ref.formatted_ieee = styles["formatted_ieee"]
        ref.formatted_custom = styles["formatted_custom"]
        ref.formatted_apa = styles["formatted_apa"]
        if ref.verification_status == "verified":
            verified_count += 1
    db.commit()
    return {"total": len(refs), "verified": verified_count, "needs_manual_verification": len(refs) - verified_count}


@router.delete("/reports/{report_id}/references/{ref_id}")
def delete_reference(report_id: str, ref_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    ref = db.query(ReportReference).filter(ReportReference.id == ref_id, ReportReference.report_id == report.id).first()
    if not ref:
        raise HTTPException(status_code=404, detail="Reference not found")
    db.delete(ref)
    db.flush()
    # Renumber remaining citation keys cleanly
    rem = db.query(ReportReference).filter(ReportReference.report_id == report.id).order_by(ReportReference.citation_key).all()
    for idx, r in enumerate(rem, 1):
        r.citation_key = idx
        styles = format_all_styles({
            "authors": r.authors, "title": r.title, "venue": r.venue,
            "publisher": r.publisher, "year": r.year, "volume": r.volume,
            "issue": r.issue, "pages": r.pages, "doi": r.doi, "url": r.url,
        }, idx)
        r.formatted_ieee = styles["formatted_ieee"]
        r.formatted_custom = styles["formatted_custom"]
        r.formatted_apa = styles["formatted_apa"]
    db.commit()
    return {"message": "Reference deleted and bibliography renumbered"}
