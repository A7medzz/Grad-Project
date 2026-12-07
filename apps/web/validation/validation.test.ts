/**
 * Dataset-backed validation for the three implemented features.
 *   F02 intake       — AraFacts articles, AraStance news articles, SemEval English posts, AraFacts URLs
 *   F01 search       — AraStance claim→article (AR→AR) and SemEval four language directions
 *   F04 prior checks — AraFacts description→claim, SemEval monolingual post→fact-check, slot perturbations
 *
 * Hard `expect`s guard behaviour that must always hold (offsets, URL guard, slot logic).
 * Retrieval quality is measured and written to eval/reports — it is reported, not gated,
 * because the browser mock is a stand-in for BGE-M3 + reranking in core/retrieval.
 *
 * Fixtures: python -I scripts/build_fixtures.py   Run: npm run validate
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { afterAll, describe, expect, it } from 'vitest'
import { checkUrl } from '../src/api/mock/server'
import { Bm25Index, compareSlots, detectLanguage, extractSlots, MAX_PASSAGE_CHARS, normalize, overlapRanker, type Ranked, splitPassages } from '../src/api/mock/nlp'

const FIX = new URL('../../../data/fixtures/', import.meta.url)
const REPORTS = new URL('../../../eval/reports/', import.meta.url)
const load = <T,>(name: string): T => JSON.parse(readFileSync(new URL(name, FIX), 'utf-8')) as T

type Doc = { id: string; text: string }
type Query = { id: string; text: string; relevant: string[] }
type Metrics = { queries: number; 'S@1': number; 'S@10': number; 'R@10': number; 'MRR@10': number; msPerQuery: number }

const report: Record<string, unknown> = { generatedAt: new Date().toISOString() }
const examples: Record<string, unknown[]> = {}
const round = (x: number) => Math.round(x * 1000) / 1000

function evaluate(queries: Query[], rank: (q: string) => Ranked[]): Metrics {
  let s1 = 0, s10 = 0, r10 = 0, mrr = 0
  const t0 = performance.now()
  for (const q of queries) {
    const top = rank(q.text).map((r) => r.id)
    const rel = new Set(q.relevant)
    const first = top.findIndex((id) => rel.has(id))
    if (first === 0) s1++
    if (first >= 0) { s10++; mrr += 1 / (first + 1) }
    r10 += top.filter((id) => rel.has(id)).length / rel.size
  }
  const n = queries.length
  return { queries: n, 'S@1': round(s1 / n), 'S@10': round(s10 / n), 'R@10': round(r10 / n), 'MRR@10': round(mrr / n), msPerQuery: round((performance.now() - t0) / n) }
}

function compare(docs: Doc[], queries: Query[]) {
  const overlap = overlapRanker(docs)
  const bm25 = new Bm25Index(docs)
  return { mockOverlap: evaluate(queries, (q) => overlap(q, 10)), bm25: evaluate(queries, (q) => bm25.search(q, 10)) }
}

// ----------------------------------------------------------------------------- F02
describe('F02 content intake', () => {
  const fx = load<{ articles: Array<{ id: string; dataset: string; lang: 'ar' | 'en'; text: string }>; urls: Array<{ url: string; expected: string }> }>('intake.json')

  it('splits every real article into passages whose offsets reproduce the original text exactly', () => {
    let passages = 0
    const lengths: number[] = []
    for (const a of fx.articles) {
      const ps = splitPassages(a.text)
      lengths.push(...ps.map((p) => p.text.length))
      expect(ps.length, a.id).toBeGreaterThan(0)
      let prevEnd = 0
      for (const p of ps) {
        expect(a.text.slice(p.start, p.end), a.id).toBe(p.text)
        expect(p.start, a.id).toBeGreaterThanOrEqual(prevEnd)
        prevEnd = p.end
      }
      // Nothing but whitespace is lost between passages.
      expect(ps.map((p) => p.text).join('').replace(/\s+/g, ''), a.id).toBe(a.text.replace(/\s+/g, ''))
      passages += ps.length
    }
    lengths.sort((x, y) => x - y)
    report.F02_passages = {
      articles: fx.articles.length,
      passages,
      avgPerArticle: round(passages / fx.articles.length),
      medianChars: lengths[Math.floor(lengths.length / 2)],
      maxChars: lengths[lengths.length - 1],
      overLimit: round(lengths.filter((l) => l > MAX_PASSAGE_CHARS).length / lengths.length),
    }
  })

  it('identifies the language of real Arabic and English content', () => {
    const misses = fx.articles.filter((a) => detectLanguage(a.text) !== a.lang).map((a) => ({ id: a.id, gold: a.lang, got: detectLanguage(a.text), sample: a.text.slice(0, 120) }))
    const byDataset: Record<string, { n: number; correct: number }> = {}
    for (const a of fx.articles) {
      const d = (byDataset[a.dataset] ??= { n: 0, correct: 0 })
      d.n++
      if (detectLanguage(a.text) === a.lang) d.correct++
    }
    report.F02_languageId = { accuracy: round(1 - misses.length / fx.articles.length), byDataset }
    examples.F02_languageMisses = misses
    expect(misses.length / fx.articles.length).toBeLessThanOrEqual(0.05)
  })

  it('normalisation is idempotent and keeps digits on real Arabic text', () => {
    for (const a of fx.articles) {
      const n = normalize(a.text)
      expect(normalize(n), a.id).toBe(n)
      expect((n.match(/[0-9]/g) ?? []).length, a.id).toBeGreaterThanOrEqual((a.text.match(/[0-9]/g) ?? []).length)
    }
  })

  it('URL guard accepts real source URLs and rejects unsafe ones', () => {
    const wrong = fx.urls.map((u) => ({ ...u, got: checkUrl(u.url) })).filter((u) => u.got !== u.expected)
    const real = fx.urls.filter((u) => u.expected === 'ok').length
    report.F02_urlGuard = { cases: fx.urls.length, realSourceUrls: real, unsafeCases: fx.urls.length - real, mismatches: wrong.length }
    examples.F02_urlMismatches = wrong
    expect(wrong).toEqual([])
  })
})

// ----------------------------------------------------------------------------- F01
describe('F01 bilingual search', () => {
  const fx = load<{
    arastance: { docs: Doc[]; queries: Query[] }
    directions: { sets: Record<string, { docs: Doc[]; queries: Query[] }> }
  }>('search.json')

  it('AraStance: claim → related news articles (AR→AR)', () => {
    const r = compare(fx.arastance.docs, fx.arastance.queries)
    report.F01_arastance = { docs: fx.arastance.docs.length, ...r }
    expect(r.bm25.queries).toBe(fx.arastance.queries.length)
  })

  it('SemEval: the four language directions', () => {
    const out: Record<string, unknown> = {}
    for (const [dir, set] of Object.entries(fx.directions.sets)) out[dir] = { docs: set.docs.length, ...compare(set.docs, set.queries) }
    report.F01_directions = out
    expect(Object.keys(out)).toEqual(['AR→AR', 'AR→EN', 'EN→AR', 'EN→EN'])
  }, 120_000)
})

// ----------------------------------------------------------------------------- F04
describe('F04 previous fact-checks', () => {
  const fx = load<{
    arafacts: { archive: Array<{ id: string; claim: string }>; queries: Query[] }
    semeval: Record<'ar' | 'en', { archive: Array<{ id: string; claim: string }>; queries: Query[] }>
    slotClaims: Array<{ id: string; claim: string }>
    goldPairsWithNumbers: Array<{ post: string; factCheck: string; lang: string }>
  }>('prior_checks.json')
  const asDocs = (a: Array<{ id: string; claim: string }>) => a.map((x) => ({ id: x.id, text: x.claim }))

  it('AraFacts: how a claim circulated → the archived fact-check', () => {
    report.F04_arafacts = { archive: fx.arafacts.archive.length, ...compare(asDocs(fx.arafacts.archive), fx.arafacts.queries) }
  }, 60_000)

  it('SemEval monolingual: social post → previously fact-checked claim', () => {
    report.F04_semeval = {
      ar: { archive: fx.semeval.ar.archive.length, ...compare(asDocs(fx.semeval.ar.archive), fx.semeval.ar.queries) },
      en: { archive: fx.semeval.en.archive.length, ...compare(asDocs(fx.semeval.en.archive), fx.semeval.en.queries) },
    }
  }, 60_000)

  it('context slots: identical claims never "differ"; changed years and added negation always do', () => {
    const toArabicDigits = (s: string) => s.replace(/[0-9]/g, (d) => String.fromCharCode(0x660 + Number(d)))
    let withDate = 0, withQty = 0, numberFlagged = 0, numbers = 0, negationCases = 0
    const missedNumbers: unknown[] = []
    for (const { id, claim } of fx.slotClaims) {
      const s = extractSlots(claim)
      expect(compareSlots(s, s).some((c) => c.status === 'differs'), id).toBe(false)
      if (s.date) withDate++
      if (s.quantity) withQty++

      // Year changed by 3 → date must differ whenever a date was detected.
      const year = normalize(claim).match(/\b(19|20)\d{2}\b/)
      if (year && s.date) {
        const y = String(Number(year[0]) - 3)
        const changed = claim.includes(year[0]) ? claim.replace(year[0], y) : claim.replace(toArabicDigits(year[0]), toArabicDigits(y))
        expect(compareSlots(s, extractSlots(changed)).find((c) => c.slot === 'date')?.status, id).toBe('differs')
      }

      // Any number changed (+7) → measure how often some slot flags it.
      const num = claim.match(/[0-9]+|[٠-٩]+/)
      if (num) {
        numbers++
        const ascii = num[0].match(/[0-9]/) !== null
        const value = Number(normalize(num[0])) + 7
        const changed = claim.replace(num[0], ascii ? String(value) : toArabicDigits(String(value)))
        if (compareSlots(s, extractSlots(changed)).some((c) => c.status === 'differs')) numberFlagged++
        else if (missedNumbers.length < 8) missedNumbers.push({ id, claim, changed })
      }

      // Negation added → negation slot must differ.
      if (!s.negation) {
        negationCases++
        expect(compareSlots(s, extractSlots(`ليس صحيحاً أن ${claim}`)).find((c) => c.slot === 'negation')?.status, id).toBe('differs')
      }
    }
    // False alarms: true post↔fact-check matches that the slot comparison marks as different.
    const bySlot: Record<string, number> = {}
    const falseAlarms = fx.goldPairsWithNumbers.filter((p) => {
      const diff = compareSlots(extractSlots(p.post), extractSlots(p.factCheck)).filter((c) => c.status === 'differs')
      diff.forEach((c) => { bySlot[c.slot] = (bySlot[c.slot] ?? 0) + 1 })
      return diff.length > 0
    })
    const n = fx.slotClaims.length
    report.F04_slots = {
      claims: n,
      dateDetected: round(withDate / n),
      quantityDetected: round(withQty / n),
      numberChangeFlagged: { cases: numbers, rate: round(numberFlagged / numbers) },
      negationAddedFlagged: { cases: negationCases, rate: 1 },
      falseAlarmsOnTrueMatches: { pairs: fx.goldPairsWithNumbers.length, rate: round(falseAlarms.length / Math.max(1, fx.goldPairsWithNumbers.length)), bySlot },
    }
    examples.F04_missedNumberChanges = missedNumbers
    examples.F04_falseAlarms = falseAlarms.slice(0, 5).map((p) => ({ ...p, post: p.post.slice(0, 200), factCheck: p.factCheck.slice(0, 200) }))
  })
})

afterAll(() => {
  mkdirSync(REPORTS, { recursive: true })
  writeFileSync(new URL('validation-dev.json', REPORTS), JSON.stringify({ report, examples }, null, 2), 'utf-8')
  writeFileSync(fileURLToPath(new URL('validation-dev.md', REPORTS)), toMarkdown(), 'utf-8')
})

function table(title: string, rows: Record<string, unknown>) {
  const lines = [`| ${title} | ranker | S@1 | S@10 | R@10 | MRR@10 | ms/query |`, '|---|---|---|---|---|---|---|']
  for (const [name, v] of Object.entries(rows)) {
    const r = v as Record<string, Metrics | number>
    for (const ranker of ['mockOverlap', 'bm25'] as const) {
      const m = r[ranker] as Metrics | undefined
      if (m) lines.push(`| ${name} (${m.queries} q / ${r.docs ?? r.archive} docs) | ${ranker} | ${m['S@1']} | ${m['S@10']} | ${m['R@10']} | ${m['MRR@10']} | ${m.msPerQuery} |`)
    }
  }
  return lines.join('\n')
}

function toMarkdown() {
  const r = report as Record<string, Record<string, unknown>>
  return `# Validation report — development fixtures

Generated ${report.generatedAt} by \`apps/web/validation/validation.test.ts\` on fixtures from \`scripts/build_fixtures.py\` (seed 13).
These are development checks of the browser mock, not frozen final tests.

## F02 content intake
- Passages: ${JSON.stringify(r.F02_passages)}
- Language ID: ${JSON.stringify(r.F02_languageId)}
- URL guard: ${JSON.stringify(r.F02_urlGuard)}

## F01 bilingual search
${table('AraStance', { 'AR→AR claim→article': r.F01_arastance })}

${table('SemEval direction', (r.F01_directions ?? {}) as Record<string, unknown>)}

## F04 previous fact-checks
${table('Retrieval', { 'AraFacts description→claim': r.F04_arafacts, 'SemEval AR post→fact-check': r.F04_semeval?.ar, 'SemEval EN post→fact-check': r.F04_semeval?.en })}

Context slots: \`${JSON.stringify(r.F04_slots)}\`

Examples of misses and false alarms are in \`validation-dev.json\`.
`
}
