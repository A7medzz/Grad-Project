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
    # Arabic decimal/thousands separators → ASCII so "2٫5" and "2.5" compare equal.
    return t.translate(DIGITS).replace("٪", "%").replace("٫", ".").replace("٬", ",").lower()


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
# Bilingual gazetteer: canonical name → aliases (Arabic aliases are normalised at load time).
# A city also yields its country, so "Gaza" vs "Palestine" or "Cairo" vs "Egypt" is not a contradiction.
# Generic words ("government") are deliberately absent: they never distinguish two claims.
_GAZETTEER: list[tuple[str, list[str], str | None]] = [
    ("Egypt", ["egypt", "egyptian", "مصر", "المصري", "المصريه", "المصريين"], None),
    ("Saudi Arabia", ["saudi arabia", "saudi", "السعوديه", "السعودي"], None),
    ("United Arab Emirates", ["uae", "united arab emirates", "emirates", "الامارات", "الاماراتي", "الاماراتيه"], None),
    ("Qatar", ["qatar", "قطر", "القطري", "القطريه"], None),
    ("Kuwait", ["kuwait", "الكويت", "الكويتي", "الكويتيه"], None),
    ("Bahrain", ["bahrain", "البحرين"], None),
    ("Oman", ["oman", "سلطنه عمان", "العماني"], None),
    ("Yemen", ["yemen", "اليمن", "اليمني", "اليمنيه"], None),
    ("Iraq", ["iraq", "iraqi", "العراق", "العراقي", "العراقيه"], None),
    ("Syria", ["syria", "syrian", "سوريا", "سوريه", "السوري", "السوريه"], None),
    ("Lebanon", ["lebanon", "lebanese", "لبنان", "اللبناني", "اللبنانيه"], None),
    ("Jordan", ["jordan", "jordanian", "الاردن", "الاردني", "الاردنيه"], None),
    ("Palestine", ["palestine", "palestinian", "فلسطين", "الفلسطيني", "الفلسطينيه"], None),
    ("Israel", ["israel", "israeli", "اسرائيل", "الاسرائيلي", "الاسرائيليه"], None),
    ("Libya", ["libya", "libyan", "ليبيا", "الليبي", "الليبيه"], None),
    ("Tunisia", ["tunisia", "tunisian", "تونس", "التونسي", "التونسيه"], None),
    ("Algeria", ["algeria", "algerian", "الجزائر", "الجزائري", "الجزائريه"], None),
    ("Morocco", ["morocco", "moroccan", "المغرب", "المغربي", "المغربيه"], None),
    ("Sudan", ["sudan", "sudanese", "السودان", "السوداني", "السودانيه"], None),
    ("Turkey", ["turkey", "turkish", "turkiye", "تركيا", "التركي", "التركيه"], None),
    ("Iran", ["iran", "iranian", "ايران", "الايراني", "الايرانيه"], None),
    ("Russia", ["russia", "russian", "روسيا", "الروسي", "الروسيه"], None),
    ("Ukraine", ["ukraine", "ukrainian", "اوكرانيا", "الاوكراني", "الاوكرانيه"], None),
    ("United States", ["united states", "usa", "u.s.", "america", "american", "الولايات المتحده", "امريكا", "الامريكي", "الامريكيه", "واشنطن"], None),
    ("United Kingdom", ["united kingdom", "uk", "britain", "british", "بريطانيا", "البريطاني", "البريطانيه"], None),
    ("France", ["france", "french", "فرنسا", "الفرنسي", "الفرنسيه"], None),
    ("Germany", ["germany", "german", "المانيا", "الالماني", "الالمانيه"], None),
    ("China", ["china", "chinese", "الصين", "الصيني", "الصينيه"], None),
    ("India", ["india", "indian", "الهند", "الهندي", "الهنديه"], None),
    ("Pakistan", ["pakistan", "باكستان"], None),
    ("Afghanistan", ["afghanistan", "افغانستان"], None),
    ("Cairo", ["cairo", "القاهره"], "Egypt"),
    ("Alexandria", ["alexandria", "الاسكندريه"], "Egypt"),
    ("Riyadh", ["riyadh", "الرياض"], "Saudi Arabia"),
    ("Mecca", ["mecca", "makkah", "مكه"], "Saudi Arabia"),
    ("Dubai", ["dubai", "دبي"], "United Arab Emirates"),
    ("Baghdad", ["baghdad", "بغداد"], "Iraq"),
    ("Damascus", ["damascus", "دمشق"], "Syria"),
    ("Beirut", ["beirut", "بيروت"], "Lebanon"),
    ("Gaza", ["gaza", "غزه"], "Palestine"),
    ("Jerusalem", ["jerusalem", "القدس"], None),
    ("WHO", ["who", "world health organization", "منظمه الصحه العالميه"], None),
    ("United Nations", ["united nations", "un", "الامم المتحده"], None),
    ("European Union", ["european union", "eu", "الاتحاد الاوروبي"], None),
    ("Ministry of Petroleum", ["ministry of petroleum", "petroleum ministry", "وزاره البترول"], None),
    ("Ministry of Health", ["ministry of health", "health ministry", "وزاره الصحه"], None),
]
# Arabic aliases may carry a one/two-letter proclitic (و، ب، ل، ف، ك): "وبمصر", "لمصر".
_ENTITY_RX: list[tuple[re.Pattern, str, str | None]] = []
for _name, _aliases, _parent in _GAZETTEER:
    _alts = []
    for a in _aliases:
        a = normalize(a)
        if AR_CHARS.search(a):
            _alts.append(rf"(?:^|(?<=[\s\W]))[وبلفك]{{0,2}}{re.escape(a)}(?=$|[\s\W])")
        else:
            # Very short Latin aliases (un, uk, eu, who) only count in upper case in the original text.
            _alts.append(rf"\b{re.escape(a)}\b")
    _ENTITY_RX.append((re.compile("|".join(_alts)), _name, _parent))
_SHORT_LATIN = {"un": "UN", "uk": "UK", "eu": "EU", "who": "WHO", "usa": "USA"}

_MONTH_ALT = "|".join(sorted(MONTHS, key=len, reverse=True))
YEAR = r"(?:19|20)\d{2}"  # 1500–1899 matched head-counts ("1503 people") far more often than years
NEG_EN = re.compile(r"\b(not|no|never|without|isn't|wasn't|didn't|doesn't|won't)\b")
NEG_AR = re.compile(r"(^|\s)(لا|لم|لن|ليس|ليست|غير)(\s|$)")
# "قد" + imperfect verb (قد يرتفع) hedges; "قد" + perfect verb (قد أعلنت) asserts. Imperfect 3rd person starts
# with ي/ت; "تم" is the common perfect exception.
HEDGE_AR = re.compile(r"(^|\s)(قد\s+(?:ي|ت(?!م(?:\s|$)))|ربما|يحتمل|من المحتمل|من الممكن)")
HEDGE_EN = re.compile(r"\b(may|might|could|reportedly|possibly|likely|allegedly)\b")
REPORTED = re.compile(r"\b(said|says|according|claimed|announced|stated)\b|(^|\s)[وف]?(قال|قالت|افاد|افادت|وفق|وفقا|بحسب|حسب|اعلن|اعلنت|صرح)")
SCALES = {"thousand": 1e3, "الف": 1e3, "الاف": 1e3, "million": 1e6, "مليون": 1e6, "ملايين": 1e6,
          "billion": 1e9, "bn": 1e9, "مليار": 1e9, "مليارات": 1e9, "trillion": 1e12, "تريليون": 1e12}
PERCENT = re.compile(r"^(%|percent|per cent|بالمئه|بالمائه|في المئه|في المائه)")


def extract_entities(text: str) -> list[str]:
    n = normalize(text)
    out: list[str] = []
    for rx, name, parent in _ENTITY_RX:
        for m in rx.finditer(n):
            tok = m.group().strip()
            if tok in _SHORT_LATIN and _SHORT_LATIN[tok] not in text:
                continue  # "who"/"un" as ordinary words, not the organisation
            for e in (name, parent):
                if e and e not in out:
                    out.append(e)
            break
    return out


def _number_value(raw: str, rest: str) -> str:
    """'1,500' → '1500'; '1.5 million' / '1.5 مليون' → '1500000'. Returns a canonical string."""
    value = re.sub(r",(?=\d{3}(?!\d))", "", raw)
    word = re.split(r"[^\w]+", rest, maxsplit=1)[0] if rest else ""
    scale = SCALES.get(word)
    try:
        v = float(value)
    except ValueError:
        return value
    if scale:
        v *= scale
    return str(int(v)) if v == int(v) else f"{v:g}"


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
        month = day = None
        for tok in tokenize(text):
            if tok in MONTHS:
                month = MONTHS[tok]
        # "13 أكتوبر" / "13 October" / "October 13": a day is only taken next to a month name.
        dm = re.search(rf"(?<![\d.,])(\d{{1,2}})\s+(?:من\s+)?(?:ال)?({_MONTH_ALT})", n) or None
        md = None if dm else re.search(rf"({_MONTH_ALT})\s+(\d{{1,2}})(?!\d|[.,]\d)", n)
        if dm and 1 <= int(dm[1]) <= 31:
            day, month = dm[1].zfill(2), MONTHS[dm[2]]; used.append(dm.span(1))
        elif md and 1 <= int(md[2]) <= 31:
            day, month = md[2].zfill(2), MONTHS[md[1]]; used.append(md.span(2))
        if year:
            used.append(year.span())
            date = f"{year[0]}-{month}-{day}" if month and day else f"{year[0]}-{month}" if month else year[0]
        elif month:
            date = f"--{month}-{day}" if day else f"--{month}"   # no year: compared on month/day only

    quantities: list[str] = []
    for num in re.finditer(r"\d+(?:[.,]\d+)*", n):
        s, e = num.span()
        if any(s < b and e > a for a, b in used):
            continue
        rest = n[e:].strip()
        nxt = re.split(r"[^\w%]+", rest)[0] if rest else ""
        if nxt in MONTHS or nxt.removeprefix("ال") in MONTHS:
            continue
        value = _number_value(num[0], rest)
        q = f"{value} %" if PERCENT.match(rest) else value
        if q not in quantities:
            quantities.append(q)
    quantity = next((q for q in quantities if q.endswith("%")), quantities[0] if quantities else None)

    entities = extract_entities(text)
    # Polarity, not presence: "ليس صحيحاً أن ... لم يعلن" / "not true that ... didn't" is a positive statement.
    # NEG_AR needs whitespace around the cue, so "X ولا Y" continuations are not counted twice.
    cues = len(NEG_EN.findall(n)) + len(re.findall(r"(?<!\S)(?:لا|لم|لن|ليس|ليست|غير)(?!\S)", n))
    negation = cues % 2 == 1
    if HEDGE_EN.search(n) or HEDGE_AR.search(n):
        modality = "hedged"
    elif REPORTED.search(n):
        modality = "reported"
    else:
        modality = "asserted"
    return {"date": date, "quantity": quantity, "quantities": quantities, "entity": entities[0] if entities else None,
            "entities": entities, "negation": negation, "modality": modality}


def _date_parts(d: str | None) -> tuple:
    """'2026-12-07' → ('2026','12','07'); '2026-12' → ('2026','12',None); '--10-13' → (None,'10','13')."""
    if not d:
        return (None, None, None)
    m = re.fullmatch(r"(\d{4}|-)(?:-(\d{2}))?(?:-(\d{2}))?", d.strip())
    if not m:
        return (d.strip(), None, None)
    return (None if m[1] == "-" else m[1], m[2], m[3])


def _entity_set(slots: dict) -> set[str]:
    if slots.get("entities"):
        return {e.strip().lower() for e in slots["entities"] if e}
    e = slots.get("entity")
    if not e:
        return set()
    # A hand-typed entity ("مصر", "Egypt") is resolved through the gazetteer when possible.
    return {x.lower() for x in (extract_entities(e) or [e.strip()])}


def compare_slots(ours: dict, theirs: dict) -> list[dict]:
    """Slot-by-slot comparison. Equivalent expressions are normalised first (scaled numbers, Arabic/English
    entity names, city→country); a slot missing on either side is 'unknown', never a contradiction."""
    def text(v):
        return v if v is not None else "—"

    def date_cmp():
        a, b = _date_parts(ours.get("date")), _date_parts(theirs.get("date"))
        shared = [i for i in range(3) if a[i] is not None and b[i] is not None]
        if not shared:
            return "unknown"
        # A day without its month (or month without year on one side) is still compared component-wise.
        return "match" if all(a[i] == b[i] for i in shared) else "differs"

    def qty_cmp():
        a, b = ours.get("quantity"), theirs.get("quantity")
        if a is None or b is None:
            return "unknown"
        bare = lambda q: re.sub(r"\s*%$", "", q)
        sa = {bare(q) for q in (ours.get("quantities") or [a])}
        sb = {bare(q) for q in (theirs.get("quantities") or [b])}
        # Same rule as entities: extra numbers on one side are fine; a number replaced on both sides is not.
        return "differs" if (sa - sb) and (sb - sa) else "match"

    def entity_cmp():
        a, b = _entity_set(ours), _entity_set(theirs)
        if not a or not b:
            return "unknown"
        # One side naming extra entities (a subset) is normal: archive claims are shorter. Each side naming an
        # entity the other lacks means one was replaced ("Egypt" → "Sudan") → a material difference.
        return "differs" if (a - b) and (b - a) else "match"

    def modality_cmp():
        a, b = ours.get("modality") or "asserted", theirs.get("modality") or "asserted"
        # Attribution ("X said") does not change the proposition; hedging does.
        return "match" if (a == "hedged") == (b == "hedged") else "differs"

    def entity_text(s):
        es = s.get("entities") or ([s["entity"]] if s.get("entity") else [])
        return ", ".join(es) if es else "—"

    return [
        {"slot": "date", "ours": text(ours.get("date")), "theirs": text(theirs.get("date")), "status": date_cmp()},
        {"slot": "quantity", "ours": text(ours.get("quantity")), "theirs": text(theirs.get("quantity")), "status": qty_cmp()},
        {"slot": "entity", "ours": entity_text(ours), "theirs": entity_text(theirs), "status": entity_cmp()},
        {"slot": "negation", "ours": "yes" if ours.get("negation") else "no", "theirs": "yes" if theirs.get("negation") else "no",
         "status": "match" if bool(ours.get("negation")) == bool(theirs.get("negation")) else "differs"},
        {"slot": "modality", "ours": ours.get("modality") or "asserted", "theirs": theirs.get("modality") or "asserted", "status": modality_cmp()},
    ]


SAME_CLAIM_MIN_SIMILARITY = 0.85
# Topical floor for "same claim". A single agreeing slot ("48 hours") is not enough on its own: an unrelated
# archive claim sharing a number was labelled "same claim" at cosine 0.01. 98% of correct fact-checks score
# ≥ 0.50 (eval/reports/backend-validation.md, similarity-gate table); without vectors, half of the claim's
# content words must occur in the checked claim.
SAME_CLAIM_MIN_TOPIC_COSINE = 0.50
SAME_CLAIM_MIN_TOPIC_OVERLAP = 0.50


def match_kind(comparison: list[dict], similarity: float | None = None, overlap: float | None = None) -> str:
    """same_claim: on topic, no slot contradicts, and either an informative slot (date, quantity,
    entity) agrees or the meaning is near-identical. Anything else → related claim."""
    if any(c["status"] == "differs" for c in comparison):
        return "related_different"
    if similarity is not None:
        on_topic = similarity >= SAME_CLAIM_MIN_TOPIC_COSINE
    elif overlap is not None:
        on_topic = overlap >= SAME_CLAIM_MIN_TOPIC_OVERLAP
    else:
        on_topic = True  # slot-only comparison (no retrieval signal available to the caller)
    if not on_topic:
        return "related_different"
    informative = sum(c["status"] == "match" for c in comparison if c["slot"] in ("date", "quantity", "entity"))
    if informative >= 1 or (similarity is not None and similarity >= SAME_CLAIM_MIN_SIMILARITY):
        return "same_claim"
    return "related_different"


# What the user is shown. `match_kind` stays the binary decision (stored runs, eval); `relation` splits
# "related — different claim" into the three cases users could not tell apart in one table:
#   same_claim          — the publisher's verdict is about this claim (still historical, still to be read)
#   different_details   — same story, but a date/number/place/negation/hedge was replaced: do NOT reuse
#   same_topic          — on topic, no contradiction, but not enough shared detail to call it the same claim
#   loosely_related     — shares a few words only; background at best (cosine below the topical floor)
RELATIONS = ("same_claim", "different_details", "same_topic", "loosely_related")


def on_topic(similarity: float | None, overlap: float | None) -> bool:
    if similarity is not None:
        return similarity >= SAME_CLAIM_MIN_TOPIC_COSINE
    if overlap is not None:
        return overlap >= SAME_CLAIM_MIN_TOPIC_OVERLAP
    return True


def match_relation(comparison: list[dict], similarity: float | None = None, overlap: float | None = None) -> str:
    if match_kind(comparison, similarity, overlap) == "same_claim":
        return "same_claim"
    if not on_topic(similarity, overlap):
        return "loosely_related"
    if any(c["status"] == "differs" for c in comparison):
        return "different_details"
    return "same_topic"


# ------------------------------------------------------------------ publisher verdicts → internal labels
# The publisher's own wording is always shown and stored unchanged; this mapping is a separate, internal
# label used only for filtering and statistics. Unmapped wording stays 'other' — never guessed.
VERDICT_LABELS = ("false", "misleading", "mixed", "true", "unproven", "satire", "other")
_VERDICT_MAP = [
    ("satire", ["ساخر", "سخريه", "sarcastic", "satire"]),
    ("mixed", ["صحيح جزئيا", "partially", "زائف جزئيا", "خطا جزئيا", "مختلط", "conflicting evidence", "cherrypicking", "mixture", "half true"]),
    ("misleading", ["مضلل", "تضليل", "misleading", "خارج السياق", "سياق", "مجتزا", "مجترا", "انتقائي", "عنوان مضلل", "تلاعب", "اثاره",
                    "missing-content", "missing context", "deceptive", "غير دقيق", "معدله", "انحياز", "معلومات علميه ناقصه"]),
    ("false", ["زائف", "خطا", "كذب", "غير صحيح", "fake", "false", "refuted", "خرافه", "نظريه المؤامره", "احتيال", "pants on fire", "incorrect"]),
    ("unproven", ["غير مؤكد", "مشكوك فيه", "not enough evidence", "unproven", "unverified"]),
    ("true", ["صحيح", "correct", "true", "supported", "مؤكد", "حقيقه", "accurate"]),
]


def verdict_label(original: str | None) -> str | None:
    if not original or not original.strip():
        return None
    n = normalize(original).replace("-", " ")
    for label, keys in _VERDICT_MAP:
        if any(normalize(k).replace("-", " ") in n for k in keys):
            return label
    return "other"
