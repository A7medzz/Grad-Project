"""Text preparation: language ID, Arabic-aware normalisation, tokenisation, passages,
context slots. Mirrors apps/web/src/api/mock/nlp.ts so UI previews and server results agree.
Original text is never modified; normalised forms are only used for matching."""
from __future__ import annotations

import re
import unicodedata

AR_CHARS = re.compile(r"[؀-ۿ]")
LATIN_CHARS = re.compile(r"[A-Za-z]")
DIACRITICS = re.compile(r"[ً-ٰٟـ]")
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
AR_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال")
TOKEN_SPLIT = re.compile(r"[^\w%]+|_")


def detect_language(text: str) -> str:
    ar = len(AR_CHARS.findall(text))
    la = len(LATIN_CHARS.findall(text))
    if ar + la == 0:
        return "unknown"
    ratio = ar / (ar + la)
    return "ar" if ratio > 0.8 else "en" if ratio < 0.2 else "mixed"


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text)
    t = DIACRITICS.sub("", t)
    t = re.sub("[إأآٱ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    return t.translate(DIGITS).replace("٪", "%").lower()


def tokenize(text: str) -> list[str]:
    out = []
    for tok in TOKEN_SPLIT.split(normalize(text)):
        if not tok:
            continue
        for p in AR_PREFIXES:
            if tok.startswith(p) and len(tok) - len(p) >= 3:
                tok = tok[len(p):]
                break
        out.append(tok)
    return out


# ------------------------------------------------------------------ passages
MAX_PASSAGE_CHARS = 600
SENTENCE_END = re.compile(r"[.!?؟؛]")


def split_passages(text: str) -> list[dict]:
    """Passages with exact offsets into `text`. Each line is a paragraph; long
    paragraphs are grouped into sentence chunks of up to MAX_PASSAGE_CHARS."""
    out: list[dict] = []

    def push(start: int, end: int) -> None:
        seg = text[start:end]
        lead = len(seg) - len(seg.lstrip())
        t = seg.strip()
        if t:
            out.append({"start": start + lead, "end": start + lead + len(t), "text": t})

    for m in re.finditer(r"[^\n]+", text):
        start, end = m.start(), m.end()
        if len(m.group().strip()) <= MAX_PASSAGE_CHARS:
            push(start, end)
            continue
        bounds = [i + 1 for i in range(start, end) if SENTENCE_END.match(text[i]) and (i + 1 == end or text[i + 1].isspace())]
        if not bounds or bounds[-1] != end:
            bounds.append(end)
        chunk_start = chunk_end = start
        for b in bounds:
            if b - chunk_start > MAX_PASSAGE_CHARS and chunk_end > chunk_start:
                push(chunk_start, chunk_end)
                chunk_start = chunk_end
            chunk_end = b
        push(chunk_start, chunk_end)
    return out


# ------------------------------------------------------------------ context slots (improvement A)
MONTHS = {
    "january": "01", "february": "02", "march": "03", "april": "04", "may": "05", "june": "06", "july": "07",
    "august": "08", "september": "09", "october": "10", "november": "11", "december": "12",
    "يناير": "01", "فبراير": "02", "مارس": "03", "ابريل": "04", "مايو": "05", "يونيو": "06", "يوليو": "07",
    "اغسطس": "08", "سبتمبر": "09", "اكتوبر": "10", "نوفمبر": "11", "ديسمبر": "12",
}
ENTITIES = [
    (re.compile(r"وزاره البترول|ministry of petroleum|petroleum ministry"), "Ministry of Petroleum"),
    (re.compile(r"الحكومه|government"), "Government"),
]
YEAR = r"(?:1[5-9]|20)\d{2}"
NEG_EN = re.compile(r"\b(not|no|never|without)\b")
NEG_AR = re.compile(r"(^|\s)(لا|لم|لن|ليس|ليست|غير)(\s|$)")


def extract_slots(text: str) -> dict:
    n = normalize(text)
    used: list[tuple[int, int]] = []
    date = None
    # Digit lookarounds, not \b: in Python, Arabic letters are word characters ("2021م").
    iso = re.search(rf"(?<!\d)({YEAR})-(\d{{1,2}})-(\d{{1,2}})(?!\d)", n)
    dmy = None if iso else re.search(rf"(?<!\d)(\d{{1,2}})[/.-](\d{{1,2}})[/.-]({YEAR})(?!\d)", n)
    if iso:
        used.append(iso.span()); date = f"{iso[1]}-{iso[2].zfill(2)}-{iso[3].zfill(2)}"
    elif dmy:
        used.append(dmy.span()); date = f"{dmy[3]}-{dmy[2].zfill(2)}-{dmy[1].zfill(2)}"
    else:
        year = re.search(rf"(?<![\d.,]){YEAR}(?![\d]|[.,]\d)", n)
        month = None
        for tok in tokenize(text):
            if tok in MONTHS:
                month = MONTHS[tok]
        if year:
            used.append(year.span()); date = f"{year[0]}-{month}" if month else year[0]

    quantities: list[str] = []
    for num in re.finditer(r"\d+(?:[.,]\d+)*", n):
        s, e = num.span()
        if any(s < b and e > a for a, b in used):
            continue
        rest = n[e:].strip()
        nxt = re.split(r"[^\w%]+", rest)[0] if rest else ""
        if nxt in MONTHS or nxt.removeprefix("ال") in MONTHS:
            continue
        value = re.sub(r",(?=\d{3}\b)", "", num[0])
        quantities.append(f"{value} %" if re.match(r"^(%|percent|بالمئه|في المئه)", rest) else value)
    quantity = next((q for q in quantities if q.endswith("%")), quantities[0] if quantities else None)

    entity = next((name for rx, name in ENTITIES if rx.search(n)), None)
    negation = bool(NEG_EN.search(n) or NEG_AR.search(n))
    if re.search(r"\b(may|might|could|reportedly)\b|(^|\s)(قد|ربما)(\s|$)", n):
        modality = "hedged"
    elif re.search(r"\b(said|according)\b|(^|\s)(قال|افاد|وفق)", n):
        modality = "reported"
    else:
        modality = "asserted"
    return {"date": date, "quantity": quantity, "quantities": quantities, "entity": entity, "negation": negation, "modality": modality}


def compare_slots(ours: dict, theirs: dict) -> list[dict]:
    def text(v):
        return v if v is not None else "—"

    def cmp(a, b):
        return "unknown" if a is None or b is None else "match" if a == b else "differs"

    def date_cmp():
        a, b = ours.get("date"), theirs.get("date")
        if not a or not b:
            return "unknown"
        k = min(len(a), len(b))
        return "match" if a[:k] == b[:k] else "differs"

    def qty_cmp():
        a, b = ours.get("quantity"), theirs.get("quantity")
        if a is None or b is None:
            return "unknown"
        bare = lambda q: re.sub(r"\s*%$", "", q)
        sa = {bare(q) for q in (ours.get("quantities") or [a])}
        sb = {bare(q) for q in (theirs.get("quantities") or [b])}
        return "match" if bare(b) in sa or bare(a) in sb else "differs"

    return [
        {"slot": "date", "ours": text(ours.get("date")), "theirs": text(theirs.get("date")), "status": date_cmp()},
        {"slot": "quantity", "ours": text(ours.get("quantity")), "theirs": text(theirs.get("quantity")), "status": qty_cmp()},
        {"slot": "entity", "ours": text(ours.get("entity")), "theirs": text(theirs.get("entity")), "status": cmp(ours.get("entity"), theirs.get("entity"))},
        {"slot": "negation", "ours": "yes" if ours.get("negation") else "no", "theirs": "yes" if theirs.get("negation") else "no",
         "status": "match" if bool(ours.get("negation")) == bool(theirs.get("negation")) else "differs"},
    ]


SAME_CLAIM_MIN_SIMILARITY = 0.85


def match_kind(comparison: list[dict], similarity: float | None = None) -> str:
    """same_claim: no slot contradicts, and either an informative slot (date, quantity,
    entity) agrees or the meaning is near-identical. Anything that differs → related claim."""
    if any(c["status"] == "differs" for c in comparison):
        return "related_different"
    informative = sum(c["status"] == "match" for c in comparison if c["slot"] in ("date", "quantity", "entity"))
    if informative >= 1 or (similarity is not None and similarity >= SAME_CLAIM_MIN_SIMILARITY):
        return "same_claim"
    return "related_different"
