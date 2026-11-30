"""Content intake: pasted text, article URLs (trafilatura) and text-based PDFs (PyMuPDF).

Each extractor returns an Extraction or raises IntakeError(outcome, message_key).
`outcome` follows the job contract: rejected (never retry), unsupported (input we can't
handle), source_error (network/server problem — retryable). Limits mirror DEC-04 proposals."""
from __future__ import annotations

import ipaddress
import re
import socket
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urljoin, urlsplit

import httpx

from .nlp import detect_language, split_passages

MAX_TEXT_CHARS = 50_000
MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 200
MAX_HTML_BYTES = 5 * 1024 * 1024
FETCH_TIMEOUT = 15.0
MAX_REDIRECTS = 5
MIN_CHARS_PER_PAGE = 20  # below this on average, a PDF is treated as image-only
SHORT_ARTICLE_CHARS = 500  # shorter URL extractions are reported as partial
USER_AGENT = "Mozilla/5.0 (compatible; InvestigationPlatform/0.1; research prototype)"


class IntakeError(Exception):
    def __init__(self, outcome: str, message_key: str):
        super().__init__(message_key)
        self.outcome = outcome
        self.message_key = message_key


@dataclass
class Extraction:
    title: str
    outlet: str
    language: str
    original_text: str
    passages: list[dict]  # {start, end, text, page}
    canonical_url: str | None = None
    published_at: str | None = None
    page_count: int | None = None
    outcome: str = "ok"  # ok | partial
    notes: list[str] = field(default_factory=list)


# --------------------------------------------------------------------- text
def from_text(text: str, title: str | None = None) -> Extraction:
    if not text.strip():
        raise IntakeError("rejected", "jobs.msg.empty")
    if len(text) > MAX_TEXT_CHARS:
        raise IntakeError("rejected", "jobs.msg.tooLong")
    parts = [{**p, "page": None} for p in split_passages(text)]
    return Extraction(title=(title or "").strip() or text.strip().splitlines()[0][:80], outlet="pasted text",
                      language=detect_language(text), original_text=text, passages=parts)


# --------------------------------------------------------------------- URL guard
BLOCKED_NAMES = {"localhost", "metadata", "metadata.google.internal"}


def check_url_syntax(raw: str) -> str:
    """'ok' | 'invalid' | 'scheme' | 'blocked' — literal checks, same rules as the web client."""
    try:
        u = urlsplit(raw.strip())
    except ValueError:
        return "invalid"
    if u.scheme not in ("http", "https"):
        return "scheme" if u.scheme else "invalid"
    host = (u.hostname or "").rstrip(".").lower()
    if not host:
        return "invalid"
    if host in BLOCKED_NAMES or host.endswith(".localhost") or host.endswith(".internal"):
        return "blocked"
    try:
        if not ipaddress.ip_address(host).is_global:
            return "blocked"
    except ValueError:
        pass
    return "ok"


def resolve_is_public(host: str, port: int) -> bool:
    """Every resolved address must be public (blocks DNS names pointing at private ranges)."""
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise IntakeError("source_error", "jobs.msg.dnsFailed")
    return all(ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos)


def safe_fetch(url: str, transport: httpx.BaseTransport | None = None) -> tuple[str, str]:
    """GET with redirect re-validation, size and time limits. Returns (final_url, html)."""
    current = url.strip()
    with httpx.Client(follow_redirects=False, timeout=FETCH_TIMEOUT, headers={"User-Agent": USER_AGENT}, transport=transport) as client:
        for _ in range(MAX_REDIRECTS + 1):
            verdict = check_url_syntax(current)
            if verdict != "ok":
                raise IntakeError("rejected", "jobs.msg.blocked" if verdict == "blocked" else "jobs.msg.badUrl")
            u = urlsplit(current)
            if not resolve_is_public(u.hostname, u.port or (443 if u.scheme == "https" else 80)):
                raise IntakeError("rejected", "jobs.msg.blocked")
            try:
                with client.stream("GET", current) as r:
                    if r.is_redirect:
                        current = urljoin(current, r.headers.get("location", ""))
                        continue
                    if r.status_code >= 400:
                        raise IntakeError("source_error" if r.status_code >= 500 or r.status_code == 429 else "unsupported",
                                          "jobs.msg.httpError")
                    ctype = r.headers.get("content-type", "").lower()
                    if "html" not in ctype and "xml" not in ctype:
                        raise IntakeError("unsupported", "jobs.msg.notHtml")
                    body = bytearray()
                    for chunk in r.iter_bytes():
                        body.extend(chunk)
                        if len(body) > MAX_HTML_BYTES:
                            raise IntakeError("rejected", "jobs.msg.tooLarge")
                    return str(r.url), body.decode(r.encoding or "utf-8", errors="replace")
            except httpx.TimeoutException:
                raise IntakeError("source_error", "jobs.msg.timeout")
            except httpx.HTTPError:
                raise IntakeError("source_error", "jobs.msg.sourceError")
    raise IntakeError("rejected", "jobs.msg.tooManyRedirects")


def from_url(url: str) -> Extraction:
    import trafilatura

    final_url, html = safe_fetch(url)
    text = trafilatura.extract(html, url=final_url, include_comments=False, include_tables=False, favor_precision=True)
    if not text or len(text.strip()) < 80:
        raise IntakeError("unsupported", "jobs.msg.noText")
    meta = trafilatura.extract_metadata(html, default_url=final_url)
    published = None
    if meta and meta.date:
        try:
            published = datetime.fromisoformat(meta.date[:10]).date().isoformat()
        except ValueError:
            published = None
    parts = [{**p, "page": None} for p in split_passages(text)]
    host = urlsplit(final_url).hostname or "unknown"
    ex = Extraction(title=(meta.title if meta and meta.title else host), outlet=(meta.sitename if meta and meta.sitename else host),
                    language=detect_language(text), original_text=text, passages=parts, canonical_url=final_url, published_at=published)
    # Script-rendered pages often ship only the opening of the article in their HTML.
    if len(text) < SHORT_ARTICLE_CHARS:
        ex.outcome = "partial"
        ex.notes.append("short extraction — the page may load the rest with JavaScript")
    return ex


# --------------------------------------------------------------------- PDF
PRESENTATION_FORMS = re.compile(r"[ﭐ-﷿ﹰ-﻿]+")


def fix_presentation_forms(text: str) -> str:
    """ﺃﻋﻠﻨﺖ → أعلنت. Only Arabic presentation-form ranges are touched."""
    return PRESENTATION_FORMS.sub(lambda m: unicodedata.normalize("NFKC", m.group()), text)


def check_pdf_bytes(data: bytes) -> None:
    if len(data) > MAX_PDF_BYTES:
        raise IntakeError("rejected", "jobs.msg.tooLarge")
    if not data.startswith(b"%PDF-"):
        raise IntakeError("rejected", "jobs.msg.notPdf")


def from_pdf(data: bytes, file_name: str, on_page=None) -> Extraction:
    import pymupdf

    check_pdf_bytes(data)
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise IntakeError("rejected", "jobs.msg.malformedPdf")
    with doc:
        if doc.needs_pass:
            raise IntakeError("unsupported", "jobs.msg.encryptedPdf")
        n = doc.page_count
        if n > MAX_PDF_PAGES:
            raise IntakeError("rejected", "jobs.msg.tooManyPages")
        chunks, parts, empty_pages, offset = [], [], 0, 0
        for i, page in enumerate(doc, start=1):
            # No sort=True: geometric sorting reverses Arabic word order. Presentation-form
            # glyphs (common in Arabic PDFs) are mapped back to ordinary letters.
            text = fix_presentation_forms(page.get_text("text").replace("\r", "").replace("\xa0", " "))
            if not text.strip():
                empty_pages += 1
            for p in split_passages(text):
                parts.append({"start": offset + p["start"], "end": offset + p["end"], "text": p["text"], "page": i})
            chunks.append(text)
            offset += len(text) + 2  # pages joined with a blank line
            if on_page:
                on_page(i, n)
        original = "\n\n".join(chunks)
        title = (doc.metadata or {}).get("title") or file_name
    total_chars = sum(len(c.strip()) for c in chunks)
    if total_chars < MIN_CHARS_PER_PAGE * max(n, 1) and empty_pages >= n / 2:
        raise IntakeError("unsupported", "jobs.msg.imageOnly")
    ex = Extraction(title=title.strip() or file_name, outlet=file_name, language=detect_language(original), original_text=original,
                    passages=parts, page_count=n)
    if empty_pages:
        ex.outcome = "partial"
        ex.notes.append(f"{empty_pages} of {n} pages had no extractable text")
    return ex
