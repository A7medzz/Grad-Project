// Browser-side stand-ins for core/nlp. The real versions live in Python
// (CAMeL Tools, lingua, dateparser). These exist only so the UI can be exercised
// before the backend is ready — do not treat their output as evaluated behaviour.
import type { ContextSlots, Lang, SlotComparison, SlotKey } from '../types'

const AR_CHARS = /[؀-ۿ]/g
const LATIN_CHARS = /[A-Za-z]/g

export function detectLanguage(text: string): Lang {
  const ar = text.match(AR_CHARS)?.length ?? 0
  const la = text.match(LATIN_CHARS)?.length ?? 0
  if (ar + la === 0) return 'unknown'
  const ratio = ar / (ar + la)
  if (ratio > 0.8) return 'ar'
  if (ratio < 0.2) return 'en'
  return 'mixed'
}

/** Minimal search normalisation. Original text is always kept for citations. */
export function normalize(text: string): string {
  return text
    .normalize('NFKC')
    .replace(/[ً-ٰٟـ]/g, '') // diacritics + tatweel
    .replace(/[إأآٱ]/g, 'ا')
    .replace(/ى/g, 'ي')
    .replace(/ة/g, 'ه')
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x660))
    .replace(/٪/g, '%')
    .toLowerCase()
}

const AR_PREFIXES = ['وال', 'بال', 'كال', 'فال', 'لل', 'ال']

export function tokenize(text: string): string[] {
  return normalize(text)
    .split(/[^\p{L}\p{N}%]+/u)
    .filter(Boolean)
    .map((t) => {
      for (const p of AR_PREFIXES) if (t.startsWith(p) && t.length - p.length >= 3) return t.slice(p.length)
      return t
    })
}

// Tiny bilingual lexicon so cross-language demo queries return something.
// Real cross-lingual retrieval comes from BGE-M3 embeddings in core/retrieval.
const LEXICON: Record<string, string[]> = {
  بنزين: ['gasoline', 'petrol'],
  اسعار: ['prices', 'price'],
  سعر: ['price', 'prices'],
  وقود: ['fuel'],
  سولار: ['diesel'],
  ديسمبر: ['december'],
  رفع: ['raise', 'raises', 'rise', 'increase'],
  زياده: ['increase', 'rise'],
  وزاره: ['ministry'],
  بترول: ['petroleum'],
  حكومه: ['government'],
  نقل: ['transport'],
}

export function expandQuery(tokens: string[]): Set<string> {
  const out = new Set(tokens)
  for (const t of tokens) {
    for (const [ar, ens] of Object.entries(LEXICON)) {
      if (t === ar) ens.forEach((e) => out.add(e))
      if (ens.includes(t)) out.add(ar)
    }
  }
  return out
}

/** Scoring used by the mock search: matched query terms / sqrt(document term count). */
export function overlapScore(query: Set<string>, doc: Set<string>): number {
  let hit = 0
  query.forEach((t) => { if (doc.has(t)) hit++ })
  return hit ? hit / Math.sqrt(doc.size) : 0
}

export interface Ranked { id: string; score: number }

/** Pre-tokenised ranker using the mock's overlap scoring (what the app currently does). */
export function overlapRanker(docs: Array<{ id: string; text: string }>) {
  const index = docs.map((d) => ({ id: d.id, toks: new Set(tokenize(d.text)) }))
  return (query: string, k = 10): Ranked[] => {
    const q = expandQuery(tokenize(query))
    return index
      .map((d) => ({ id: d.id, score: overlapScore(q, d.toks) }))
      .filter((r) => r.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, k)
  }
}

/** Okapi BM25 over the same tokenizer — the standard lexical baseline (k1=1.2, b=0.75). */
export class Bm25Index {
  private ids: string[] = []
  private tf: Array<Map<string, number>> = []
  private len: number[] = []
  private df = new Map<string, number>()
  private avg = 0
  private k1: number
  private b: number
  constructor(docs: Array<{ id: string; text: string }>, k1 = 1.2, b = 0.75) {
    this.k1 = k1
    this.b = b
    for (const d of docs) {
      const toks = tokenize(d.text)
      const m = new Map<string, number>()
      toks.forEach((t) => m.set(t, (m.get(t) ?? 0) + 1))
      m.forEach((_, t) => this.df.set(t, (this.df.get(t) ?? 0) + 1))
      this.ids.push(d.id); this.tf.push(m); this.len.push(toks.length)
    }
    this.avg = this.len.reduce((a, b) => a + b, 0) / Math.max(1, this.len.length)
  }
  search(query: string, k = 10, expand = true): Ranked[] {
    const toks = tokenize(query)
    const terms = [...(expand ? expandQuery(toks) : new Set(toks))]
    const N = this.ids.length
    const idf = terms.map((t) => { const n = this.df.get(t) ?? 0; return Math.log(1 + (N - n + 0.5) / (n + 0.5)) })
    const out: Ranked[] = []
    for (let i = 0; i < N; i++) {
      let s = 0
      const m = this.tf[i]
      terms.forEach((t, j) => {
        const f = m.get(t)
        if (f) s += idf[j] * (f * (this.k1 + 1)) / (f + this.k1 * (1 - this.b + this.b * this.len[i] / this.avg))
      })
      if (s > 0) out.push({ id: this.ids[i], score: s })
    }
    return out.sort((a, b) => b.score - a.score).slice(0, k)
  }
}

const MONTHS: Record<string, string> = {
  january: '01', february: '02', march: '03', april: '04', may: '05', june: '06', july: '07',
  august: '08', september: '09', october: '10', november: '11', december: '12',
  يناير: '01', فبراير: '02', مارس: '03', ابريل: '04', مايو: '05', يونيو: '06', يوليو: '07',
  اغسطس: '08', سبتمبر: '09', اكتوبر: '10', نوفمبر: '11', ديسمبر: '12',
}

const ENTITIES: Array<[RegExp, string]> = [
  [/وزاره البترول|ministry of petroleum|petroleum ministry/, 'Ministry of Petroleum'],
  [/الحكومه|government/, 'Government'],
]

const pad2 = (s: string) => s.padStart(2, '0')
const YEAR = '(?:1[5-9]|20)\\d{2}' // 1500–2099: historical claims need dates too (found by dataset validation)

export function extractSlots(text: string): ContextSlots {
  const n = normalize(text)
  const used: Array<[number, number]> = [] // spans already claimed by a date
  const take = (mm: RegExpMatchArray | null) => { if (mm?.index !== undefined) used.push([mm.index, mm.index + mm[0].length]); return mm }

  // Date: ISO, then day-first numeric (d/m/yyyy, common in Arabic sources), then year (+ month name).
  let date: string | null = null
  const iso = take(n.match(new RegExp(`\\b(${YEAR})-(\\d{1,2})-(\\d{1,2})\\b`)))
  const dmy = iso ? null : take(n.match(new RegExp(`\\b(\\d{1,2})[/.-](\\d{1,2})[/.-](${YEAR})\\b`)))
  if (iso) date = `${iso[1]}-${pad2(iso[2])}-${pad2(iso[3])}`
  else if (dmy) date = `${dmy[3]}-${pad2(dmy[2])}-${pad2(dmy[1])}`
  else {
    const year = take(n.match(new RegExp(`\\b${YEAR}\\b`)))
    let month: string | undefined
    for (const tok of tokenize(text)) if (MONTHS[tok]) month = MONTHS[tok]
    if (year) date = month ? `${year[0]}-${month}` : year[0]
  }

  // Quantity: a percentage if present, otherwise the first number that is not part of a date
  // and is not a day before a month name ("26 فبراير").
  const quantities: string[] = []
  for (const num of n.matchAll(/\d+(?:[.,]\d+)*/g)) {
    const s = num.index ?? 0
    const e = s + num[0].length
    if (used.some(([a, b]) => s < b && e > a)) continue
    const next = n.slice(e).trim().split(/[^\p{L}%]+/u)[0]
    if (MONTHS[next] || MONTHS[next.replace(/^ال/, '')]) continue
    const value = num[0].replace(/,(?=\d{3}\b)/g, '')
    quantities.push(/^(%|percent|بالمئه)/.test(n.slice(e).trim()) || /^في المئه/.test(n.slice(e).trim()) ? `${value} %` : value)
  }
  const quantity = quantities.find((q) => q.endsWith('%')) ?? quantities[0] ?? null

  const entity = ENTITIES.find(([re]) => re.test(n))?.[1] ?? null
  const negation = /\b(not|no|never|without)\b/.test(n) || /(^|\s)(لا|لم|لن|ليس|ليست|غير)(\s|$)/.test(n)
  const modality: ContextSlots['modality'] = /\b(may|might|could|reportedly)\b|(^|\s)(قد|ربما)(\s|$)/.test(n)
    ? 'hedged'
    : /\b(said|according)\b|(^|\s)(قال|افاد|وفق)/.test(n)
      ? 'reported'
      : 'asserted'
  return {
    date,
    quantity,
    quantities,
    entity,
    negation,
    modality,
  }
}

export function compareSlots(ours: ContextSlots, theirs: ContextSlots): SlotComparison[] {
  const str = (v: string | null) => v ?? '—'
  const cmp = (a: string | null, b: string | null): SlotComparison['status'] =>
    a == null || b == null ? 'unknown' : a === b ? 'match' : 'differs'
  const dateCmp = (): SlotComparison['status'] => {
    if (!ours.date || !theirs.date) return 'unknown'
    const len = Math.min(ours.date.length, theirs.date.length)
    return ours.date.slice(0, len) === theirs.date.slice(0, len) ? 'match' : 'differs'
  }
  // The key quantity matches if it appears anywhere among the other text's numbers:
  // posts often carry several numbers, and only a contradiction should count as "differs".
  const qtyCmp = (): SlotComparison['status'] => {
    if (ours.quantity == null || theirs.quantity == null) return 'unknown'
    const bare = (q: string) => q.replace(/\s*%$/, '')
    const a = new Set((ours.quantities ?? [ours.quantity]).map(bare))
    const b = new Set((theirs.quantities ?? [theirs.quantity]).map(bare))
    return a.has(bare(theirs.quantity)) || b.has(bare(ours.quantity)) ? 'match' : 'differs'
  }
  const rows: Array<[SlotKey, string, string, SlotComparison['status']]> = [
    ['date', str(ours.date), str(theirs.date), dateCmp()],
    ['quantity', str(ours.quantity), str(theirs.quantity), qtyCmp()],
    ['entity', str(ours.entity), str(theirs.entity), cmp(ours.entity, theirs.entity)],
    ['negation', ours.negation ? 'yes' : 'no', theirs.negation ? 'yes' : 'no', ours.negation === theirs.negation ? 'match' : 'differs'],
  ]
  return rows.map(([slot, o, t, status]) => ({ slot, ours: o, theirs: t, status }))
}

export const MAX_PASSAGE_CHARS = 600
const SENTENCE_END = /[.!?؟؛]/

/**
 * Split text into citeable passages with exact character offsets into the original.
 * Every line is a paragraph (AraFacts/AraStance articles use single line breaks), and
 * paragraphs longer than MAX_PASSAGE_CHARS are grouped into sentence chunks.
 */
export function splitPassages(text: string): Array<{ start: number; end: number; text: string }> {
  const out: Array<{ start: number; end: number; text: string }> = []
  const push = (start: number, end: number) => {
    const seg = text.slice(start, end)
    const lead = seg.length - seg.trimStart().length
    const t = seg.trim()
    if (t) out.push({ start: start + lead, end: start + lead + t.length, text: t })
  }
  const lines = /[^\n]+/g
  let m: RegExpExecArray | null
  while ((m = lines.exec(text))) {
    const start = m.index
    const end = start + m[0].length
    if (m[0].trim().length <= MAX_PASSAGE_CHARS) { push(start, end); continue }
    // Sentence boundaries: a terminator followed by whitespace (so "32.4%" is not split).
    const bounds: number[] = []
    for (let i = start; i < end; i++) {
      if (SENTENCE_END.test(text[i]) && (i + 1 === end || /\s/.test(text[i + 1]))) bounds.push(i + 1)
    }
    if (bounds[bounds.length - 1] !== end) bounds.push(end)
    let chunkStart = start
    let chunkEnd = start
    for (const b of bounds) {
      if (b - chunkStart > MAX_PASSAGE_CHARS && chunkEnd > chunkStart) { push(chunkStart, chunkEnd); chunkStart = chunkEnd }
      chunkEnd = b
    }
    push(chunkStart, chunkEnd)
  }
  return out
}
