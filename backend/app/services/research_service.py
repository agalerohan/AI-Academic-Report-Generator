import re
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Optional

import httpx
from app.core.config import get_settings

settings = get_settings()


def _normalize_doi(doi: str) -> str:
    d = (doi or "").strip()
    d = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", d, flags=re.I)
    return d.strip().rstrip(".")


def format_reference_ieee(ref: dict[str, Any], index: int) -> str:
    authors = (ref.get("authors") or "Unknown Author").strip().rstrip(".")
    title = (ref.get("title") or "Untitled Publication").strip().rstrip(".")
    venue = (ref.get("venue") or "").strip().rstrip(".")
    volume = (ref.get("volume") or "").strip()
    issue = (ref.get("issue") or "").strip()
    pages = (ref.get("pages") or "").strip()
    year = (ref.get("year") or "").strip()
    doi = _normalize_doi(ref.get("doi") or "")

    parts = [f"[{index}] {authors}, “{title},”"]
    if venue:
        parts.append(f"{venue},")
    if volume:
        parts.append(f"vol. {volume},")
    if issue:
        parts.append(f"no. {issue},")
    if pages:
        parts.append(f"pp. {pages},")
    if year:
        parts.append(f"{year}.")
    else:
        parts[-1] = parts[-1].rstrip(",") + "."
    if doi:
        parts.append(f"https://doi.org/{doi}")
    elif ref.get("url"):
        parts.append(str(ref["url"]).strip())
    return " ".join(parts)


def format_reference_custom(ref: dict[str, Any], index: int) -> str:
    """Format matching college template 3. references and acknowledge.docx."""
    authors = (ref.get("authors") or "Unknown Author").strip().rstrip(".")
    title = (ref.get("title") or "Untitled Publication").strip().rstrip(".")
    venue = (ref.get("venue") or "Journal / Conference").strip().rstrip(".")
    year = (ref.get("year") or "n.d.").strip()
    publisher = (ref.get("publisher") or "").strip()
    volume = (ref.get("volume") or "").strip()
    pages = (ref.get("pages") or "").strip()
    doi = _normalize_doi(ref.get("doi") or "")

    segs = [f"[{index}] {authors}", f"“{title}”", venue, year]
    if publisher:
        segs.append(publisher)
    if volume:
        segs.append(f"Volume {volume}")
    if pages:
        segs.append(f"pp. {pages}")
    out = ", ".join(segs) + "."
    if doi:
        out += f" https://doi.org/{doi}"
    return out


def format_reference_apa(ref: dict[str, Any], index: int) -> str:
    authors = (ref.get("authors") or "Unknown Author").strip().rstrip(".")
    year = (ref.get("year") or "n.d.").strip()
    title = (ref.get("title") or "Untitled Publication").strip().rstrip(".")
    venue = (ref.get("venue") or "").strip().rstrip(".")
    volume = (ref.get("volume") or "").strip()
    issue = (ref.get("issue") or "").strip()
    pages = (ref.get("pages") or "").strip()
    doi = _normalize_doi(ref.get("doi") or "")

    out = f"[{index}] {authors} ({year}). {title}."
    if venue:
        out += f" {venue}"
        if volume:
            out += f", {volume}"
            if issue:
                out += f"({issue})"
        if pages:
            out += f", {pages}"
        out += "."
    if doi:
        out += f" https://doi.org/{doi}"
    return out


def format_all_styles(ref: dict[str, Any], index: int) -> dict[str, str]:
    return {
        "formatted_ieee": format_reference_ieee(ref, index),
        "formatted_custom": format_reference_custom(ref, index),
        "formatted_apa": format_reference_apa(ref, index),
    }


def _reconstruct_openalex_abstract(inv_idx: Optional[dict[str, list[int]]]) -> str:
    if not inv_idx or not isinstance(inv_idx, dict):
        return ""
    pos_map: dict[int, str] = {}
    for word, positions in inv_idx.items():
        for p in positions:
            pos_map[p] = word
    if not pos_map:
        return ""
    words = [pos_map[i] for i in sorted(pos_map.keys())[:90]]
    return " ".join(words)


def search_openalex(query: str, limit: int = 8, year_from: Optional[int] = None) -> list[dict[str, Any]]:
    """Query genuine scholarly works from OpenAlex (IEEE, Springer, Elsevier, ACM, arXiv, etc.)."""
    params: dict[str, Any] = {
        "search": query,
        "per-page": min(limit, 20),
        "sort": "relevance_score:desc",
        "mailto": settings.RESEARCH_CONTACT_EMAIL,
    }
    if year_from:
        params["filter"] = f"from_publication_date:{year_from}-01-01"
    results: list[dict[str, Any]] = []
    try:
        with httpx.Client(timeout=settings.RESEARCH_TIMEOUT_SECONDS, follow_redirects=True) as client:
            resp = client.get("https://api.openalex.org/works", params=params)
            resp.raise_for_status()
            data = resp.json()
            for item in data.get("results", []):
                title = (item.get("display_name") or item.get("title") or "").strip()
                if not title:
                    continue
                authorships = item.get("authorships") or []
                author_names = [a.get("author", {}).get("display_name", "") for a in authorships[:6]]
                author_names = [a for a in author_names if a]
                if len(authorships) > 6:
                    author_names.append("et al.")
                loc = item.get("primary_location") or {}
                src = loc.get("source") or {}
                venue = src.get("display_name") or ""
                publisher = src.get("host_organization_name") or ""
                biblio = item.get("biblio") or {}
                fp = biblio.get("first_page") or ""
                lp = biblio.get("last_page") or ""
                pages = f"{fp}–{lp}" if fp and lp else (fp or "")
                doi = _normalize_doi(item.get("doi") or "")
                results.append(
                    {
                        "authors": ", ".join(author_names) or "Unknown Authors",
                        "title": title,
                        "venue": venue,
                        "publisher": publisher,
                        "year": str(item.get("publication_year") or ""),
                        "volume": str(biblio.get("volume") or ""),
                        "issue": str(biblio.get("issue") or ""),
                        "pages": pages,
                        "doi": doi,
                        "url": f"https://doi.org/{doi}" if doi else (loc.get("landing_page_url") or item.get("id") or ""),
                        "source_db": "openalex",
                        "verification_status": "verified" if doi else "verified",
                        "verification_notes": f"Verified via OpenAlex ({item.get('cited_by_count', 0)} citations)",
                        "abstract_snippet": _reconstruct_openalex_abstract(item.get("abstract_inverted_index")),
                    }
                )
    except Exception:
        pass
    return results


def search_crossref(query: str, limit: int = 8, year_from: Optional[int] = None) -> list[dict[str, Any]]:
    """Query genuine DOI-registered publications from Crossref."""
    params: dict[str, Any] = {
        "query": query,
        "rows": min(limit, 20),
        "mailto": settings.RESEARCH_CONTACT_EMAIL,
    }
    if year_from:
        params["filter"] = f"from-pub-date:{year_from}"
    results: list[dict[str, Any]] = []
    try:
        with httpx.Client(timeout=settings.RESEARCH_TIMEOUT_SECONDS, follow_redirects=True) as client:
            resp = client.get("https://api.crossref.org/works", params=params)
            resp.raise_for_status()
            items = resp.json().get("message", {}).get("items", [])
            for item in items:
                titles = item.get("title") or []
                title = titles[0].strip() if titles else ""
                if not title:
                    continue
                authors_raw = item.get("author") or []
                author_list = []
                for a in authors_raw[:6]:
                    given = a.get("given", "")
                    family = a.get("family", "")
                    full = f"{given} {family}".strip()
                    if full:
                        author_list.append(full)
                if len(authors_raw) > 6:
                    author_list.append("et al.")
                venues = item.get("container-title") or []
                venue = venues[0].strip() if venues else ""
                pub_parts = (
                    item.get("published-print", {}).get("date-parts")
                    or item.get("published-online", {}).get("date-parts")
                    or item.get("issued", {}).get("date-parts")
                    or [[""]]
                )
                year = str(pub_parts[0][0]) if pub_parts and pub_parts[0] else ""
                doi = _normalize_doi(item.get("DOI") or "")
                results.append(
                    {
                        "authors": ", ".join(author_list) or "Unknown Authors",
                        "title": title,
                        "venue": venue,
                        "publisher": item.get("publisher") or "",
                        "year": year,
                        "volume": str(item.get("volume") or ""),
                        "issue": str(item.get("issue") or ""),
                        "pages": str(item.get("page") or ""),
                        "doi": doi,
                        "url": f"https://doi.org/{doi}" if doi else (item.get("URL") or ""),
                        "source_db": "crossref",
                        "verification_status": "verified" if doi else "needs_manual_verification",
                        "verification_notes": "Verified via Crossref DOI Registry" if doi else "No DOI returned",
                        "abstract_snippet": re.sub(r"<[^>]+>", "", item.get("abstract") or "")[:400].strip(),
                    }
                )
    except Exception:
        pass
    return results


def search_arxiv(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Query genuine preprints from arXiv API."""
    results: list[dict[str, Any]] = []
    try:
        q = urllib.parse.quote(f"all:{query}")
        url = f"https://export.arxiv.org/api/query?search_query={q}&start=0&max_results={min(limit, 10)}"
        with httpx.Client(timeout=settings.RESEARCH_TIMEOUT_SECONDS, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall("atom:entry", ns):
                title = (entry.findtext("atom:title", "", ns) or "").replace("\n", " ").strip()
                if not title:
                    continue
                authors = [a.findtext("atom:name", "", ns).strip() for a in entry.findall("atom:author", ns)[:6]]
                published = entry.findtext("atom:published", "", ns) or ""
                year = published[:4] if len(published) >= 4 else ""
                arxiv_url = (entry.findtext("atom:id", "", ns) or "").strip()
                summary = (entry.findtext("atom:summary", "", ns) or "").replace("\n", " ").strip()[:400]
                results.append(
                    {
                        "authors": ", ".join(a for a in authors if a) or "Unknown Authors",
                        "title": title,
                        "venue": "arXiv Preprint",
                        "publisher": "arXiv",
                        "year": year,
                        "volume": "",
                        "issue": "",
                        "pages": "",
                        "doi": "",
                        "url": arxiv_url,
                        "source_db": "arxiv",
                        "verification_status": "verified",
                        "verification_notes": "Verified via arXiv API",
                        "abstract_snippet": summary,
                    }
                )
    except Exception:
        pass
    return results


def search_academic_literature(query: str, limit: int = 10, year_from: Optional[int] = None) -> list[dict[str, Any]]:
    """
    Search genuine academic databases (OpenAlex + Crossref + arXiv fallback) and deduplicate.
    NEVER fabricates papers, DOIs, authors, or metrics.
    """
    combined: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    for source_fn in (
        lambda: search_openalex(query, limit=limit, year_from=year_from),
        lambda: search_crossref(query, limit=limit, year_from=year_from),
    ):
        for paper in source_fn():
            norm_title = re.sub(r"[^a-z0-9]+", "", paper["title"].lower())
            norm_doi = _normalize_doi(paper.get("doi") or "").lower()
            dedup_key = norm_doi or norm_title
            if not dedup_key or dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            combined.append(paper)
            if len(combined) >= limit:
                return combined

    if len(combined) < max(3, limit // 2):
        for paper in search_arxiv(query, limit=limit - len(combined)):
            norm_title = re.sub(r"[^a-z0-9]+", "", paper["title"].lower())
            if norm_title and norm_title not in seen_keys:
                seen_keys.add(norm_title)
                combined.append(paper)
            if len(combined) >= limit:
                break

    return combined


def verify_reference_entry(ref: dict[str, Any]) -> dict[str, Any]:
    """
    Verify an existing reference (from student input or uploaded report) against Crossref/OpenAlex.
    If unverifiable, explicitly marks verification_status='needs_manual_verification'.
    """
    doi = _normalize_doi(ref.get("doi") or "")
    title = (ref.get("title") or "").strip()
    updated = dict(ref)

    # 1. Direct DOI lookup on Crossref
    if doi:
        try:
            with httpx.Client(timeout=10, follow_redirects=True) as client:
                resp = client.get(
                    f"https://api.crossref.org/works/{urllib.parse.quote(doi)}",
                    params={"mailto": settings.RESEARCH_CONTACT_EMAIL},
                )
                if resp.status_code == 200:
                    msg = resp.json().get("message", {})
                    titles = msg.get("title") or []
                    if titles:
                        updated["title"] = updated.get("title") or titles[0]
                    venues = msg.get("container-title") or []
                    if venues and not updated.get("venue"):
                        updated["venue"] = venues[0]
                    if not updated.get("publisher") and msg.get("publisher"):
                        updated["publisher"] = msg["publisher"]
                    updated["doi"] = doi
                    updated["url"] = f"https://doi.org/{doi}"
                    updated["source_db"] = "crossref"
                    updated["verification_status"] = "verified"
                    updated["verification_notes"] = "DOI verified via Crossref"
                    return updated
        except Exception:
            pass

    # 2. Title lookup on Crossref (high similarity required — never falsely match!)
    if len(title) >= 15:
        candidates = search_crossref(title, limit=3)
        norm_target = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
        target_tokens = set(norm_target.split())
        for cand in candidates:
            norm_cand = re.sub(r"[^a-z0-9]+", " ", cand["title"].lower()).strip()
            cand_tokens = set(norm_cand.split())
            if not target_tokens or not cand_tokens:
                continue
            jaccard = len(target_tokens & cand_tokens) / max(1, len(target_tokens | cand_tokens))
            if jaccard >= 0.72:
                updated["doi"] = cand.get("doi") or updated.get("doi", "")
                updated["venue"] = updated.get("venue") or cand.get("venue", "")
                updated["publisher"] = updated.get("publisher") or cand.get("publisher", "")
                updated["year"] = updated.get("year") or cand.get("year", "")
                updated["volume"] = updated.get("volume") or cand.get("volume", "")
                updated["pages"] = updated.get("pages") or cand.get("pages", "")
                updated["url"] = cand.get("url") or updated.get("url", "")
                updated["source_db"] = "crossref"
                updated["verification_status"] = "verified"
                updated["verification_notes"] = f"Matched and verified via Crossref (title match {int(jaccard*100)}%)"
                return updated

    # 3. Could not verify — explicitly mark for manual verification
    missing = [f for f in ("authors", "title", "venue", "year", "doi") if not (updated.get(f) or "").strip()]
    updated["verification_status"] = "incomplete" if len(missing) >= 2 else "needs_manual_verification"
    updated["verification_notes"] = (
        f"Could not verify automatically; missing fields: {', '.join(missing)}"
        if missing
        else "Could not verify DOI/metadata automatically — marked for manual verification"
    )
    return updated
