// In-memory mock of the planned FastAPI endpoints. Used when VITE_API_URL is unset.
import type {
  Claim, ClaimPatch, ClaimRevision, ContextSlots, DocumentVersion, FactCheckMatch, GeneratorStatus, Investigation, Job, Passage,
  DatabaseStats, PriorCheckRun, SearchFilters, SearchResponse, SlotOverrides, SubmitInput, SummaryRun,
  AssessmentRun, ComparisonRun, Conclusion, HumanLabel, SocialConnector, SocialQuery, SocialRun, SocialSearchInput,
  ComparisonInput, ReactionAnalysis, ReactionCollectionInput, ReactionModels, ReactionTarget,
} from '../types'
import * as db from './data'
import { compareSlots, detectLanguage, expandQuery, extractSlots, normalize, overlapScore, splitPassages, tokenize } from './nlp'

const wait = (ms = 250) => new Promise((r) => setTimeout(r, ms))
const uid = (p: string) => `${p}-${Math.random().toString(36).slice(2, 9)}`
const now = () => new Date().toISOString()
const attached = new Map<string, Set<string>>()

export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string) {
    super(code)
    this.status = status
    this.code = code
  }
}

function inv(id: string): Investigation {
  const i = db.investigations.find((x) => x.id === id)
  if (!i) throw new ApiError(404, 'not_found')
  return i
}

// --- URL-fetch guard (literal-address check only; the backend re-checks after DNS + redirects)
// Exact host / IP-range checks. A prefix regex wrongly blocked names like
// "localhost-news.example" and "10news.example" (found by dataset validation).
const BLOCKED_NAMES = new Set(['localhost', 'metadata', 'metadata.google.internal'])

function isBlockedIpv4(host: string): boolean {
  const m = host.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/)
  if (!m) return false
  const [a, b] = [Number(m[1]), Number(m[2])]
  return a === 0 || a === 10 || a === 127 || (a === 169 && b === 254) || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 100 && b >= 64 && b <= 127)
}

function isBlockedIpv6(host: string): boolean {
  const h = host.replace(/^\[|\]$/g, '').toLowerCase()
  if (!h.includes(':')) return false
  return h === '::1' || h === '::' || h.startsWith('fc') || h.startsWith('fd') || h.startsWith('fe80') || h.startsWith('::ffff:')
}

export function checkUrl(raw: string): 'ok' | 'invalid' | 'scheme' | 'blocked' {
  let u: URL
  try { u = new URL(raw) } catch { return 'invalid' }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') return 'scheme'
  const host = u.hostname.toLowerCase().replace(/\.$/, '')
  if (!host) return 'invalid'
  if (BLOCKED_NAMES.has(host) || host.endsWith('.localhost') || host.endsWith('.internal')) return 'blocked'
  if (isBlockedIpv4(host) || isBlockedIpv6(host)) return 'blocked'
  return 'ok'
}

function addDocument(investigationId: string, d: Omit<DocumentVersion, 'id' | 'documentId' | 'investigationId' | 'version' | 'retrievedAt'>, parts: Array<{ page: number | null; start: number; end: number; text: string }>) {
  const id = uid('ver')
  const doc: DocumentVersion = { ...d, id, documentId: uid('doc'), investigationId, version: 1, retrievedAt: now() }
  db.documents.push(doc)
  parts.forEach((p, i) =>
    db.passages.push({
      id: `${id}-p${i + 1}`, versionId: id, page: p.page, paragraph: i + 1, charStart: p.start, charEnd: p.end,
      text: p.text, normalizedText: normalize(p.text), language: detectLanguage(p.text),
    }),
  )
  inv(investigationId).updatedAt = now()
  return doc
}

function placeholderDoc(job: Job): DocumentVersion {
  const isPdf = job.inputKind === 'pdf'
  const text = isPdf
    ? '[Mock] PDF text is extracted per page by the worker (PyMuPDF). This placeholder stands in for page 1 until apps/api exists.'
    : '[Mock] Article text is fetched and extracted by the worker (trafilatura). This placeholder stands in for the article body until apps/api exists.'
  return addDocument(job.investigationId, {
    title: job.label, outlet: isPdf ? job.label : new URL(job.label.startsWith('http') ? job.label : `https://${job.label}`).hostname,
    sourceRole: 'claim_source', origin: isPdf ? 'user_upload' : 'url_fetch', language: 'en',
    fileName: isPdf ? job.label : undefined, canonicalUrl: isPdf ? undefined : job.label, pageCount: isPdf ? 1 : undefined,
    publishedAt: null, originalText: text, placeholder: true,
  }, [{ page: isPdf ? 1 : null, start: 0, end: text.length, text }])
}

/** Advance running jobs — stands in for arq worker progress events. */
function tick(investigationId: string) {
  for (const j of db.jobs) {
    if (j.investigationId !== investigationId || j.state !== 'running') continue
    j.progress = Math.min(100, j.progress + 21)
    if (j.progress >= 100) {
      j.state = 'succeeded'
      j.outcome = 'ok'
      j.messageKey = 'jobs.msg.extracted'
      j.documentId = placeholderDoc(j).id
    }
  }
}

export const mockApi = {
  async listInvestigations(): Promise<Investigation[]> {
    await wait(150)
    return db.investigations
      .map((i) => ({ ...i, documentCount: db.documents.filter((d) => d.investigationId === i.id).length }))
      .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
  },
  async getInvestigation(id: string): Promise<Investigation> {
    await wait(100)
    const i = inv(id)
    return { ...i, documentCount: db.documents.filter((d) => d.investigationId === id).length }
  },
  async createInvestigation(title: string): Promise<Investigation> {
    await wait()
    const i: Investigation = { id: uid('inv'), title, updatedAt: now(), documentCount: 0, revision: 1, notes: '' }
    db.investigations.push(i)
    return i
  },
  async updateInvestigation(id: string, patch: { title?: string; notes?: string; revision: number }): Promise<Investigation> {
    await wait()
    const i = inv(id)
    if (patch.revision !== i.revision) throw new ApiError(409, 'revision_conflict')
    if (patch.title !== undefined) i.title = patch.title
    if (patch.notes !== undefined) i.notes = patch.notes
    i.revision += 1
    i.updatedAt = now()
    return { ...i }
  },

  // POST /investigations/{id}/documents
  async submitDocument(investigationId: string, input: SubmitInput): Promise<Job> {
    await wait(400)
    inv(investigationId)
    const base = { id: uid('job'), investigationId, createdAt: now(), progress: 0 }
    let job: Job
    if (input.kind === 'text') {
      const parts = splitPassages(input.text).map((p) => ({ ...p, page: null }))
      const doc = addDocument(investigationId, {
        title: input.title?.trim() || input.text.trim().slice(0, 60), outlet: 'pasted text',
        sourceRole: 'claim_source', origin: 'pasted_text', language: detectLanguage(input.text),
        publishedAt: null, originalText: input.text,
      }, parts)
      job = { ...base, inputKind: 'text', label: doc.title, state: 'succeeded', progress: 100, outcome: 'ok', messageKey: 'jobs.msg.extracted', documentId: doc.id }
    } else if (input.kind === 'url') {
      const check = checkUrl(input.url)
      job = check === 'ok'
        ? { ...base, inputKind: 'url', label: input.url, state: 'running', progress: 5, messageKey: 'jobs.msg.fetching' }
        : { ...base, inputKind: 'url', label: input.url, state: 'failed', outcome: 'rejected', messageKey: check === 'blocked' ? 'jobs.msg.blocked' : 'jobs.msg.badUrl' }
    } else {
      job = { ...base, inputKind: 'pdf', label: input.file.name, state: 'running', progress: 10, messageKey: 'jobs.msg.extracting' }
    }
    db.jobs.unshift(job)
    return job
  },
  async listJobs(investigationId: string): Promise<Job[]> {
    await wait(120)
    tick(investigationId)
    return db.jobs.filter((j) => j.investigationId === investigationId).map((j) => ({ ...j }))
  },
  async cancelJob(jobId: string): Promise<Job> {
    await wait()
    const j = db.jobs.find((x) => x.id === jobId)
    if (!j) throw new ApiError(404, 'not_found')
    if (j.state === 'running' || j.state === 'queued') { j.state = 'cancelled'; j.messageKey = 'jobs.msg.cancelled' }
    return { ...j }
  },
  async retryJob(jobId: string): Promise<Job> {
    await wait()
    const j = db.jobs.find((x) => x.id === jobId)
    if (!j) throw new ApiError(404, 'not_found')
    if (j.state === 'cancelled' || j.outcome === 'source_error') { j.state = 'running'; j.progress = 5; j.outcome = undefined; j.messageKey = 'jobs.msg.fetching' }
    return { ...j }
  },

  async listDocuments(investigationId: string): Promise<DocumentVersion[]> {
    await wait(120)
    return db.documents.filter((d) => d.investigationId === investigationId)
  },
  // GET /documents/{id}/versions/{version_id}/passages
  async listPassages(versionId: string, _investigationId?: string): Promise<Passage[]> {
    await wait(120)
    return db.passages.filter((p) => p.versionId === versionId)
  },

  // POST /search
  async search(investigationId: string, query: string, filters: SearchFilters): Promise<SearchResponse> {
    await wait(450)
    const q = expandQuery(tokenize(query))
    if (q.size === 0) return { results: [], partial: false, failedConnectors: [] }
    const scored = db.passages.flatMap((p) => {
      const d = db.documents.find((x) => x.id === p.versionId)
      if (!d || d.placeholder) return []
      // Access filter runs before ranking: private docs only from this investigation.
      if (d.investigationId !== null && d.investigationId !== investigationId) return []
      if (filters.scope === 'investigation' && d.investigationId !== investigationId) return []
      const lang = p.language === 'mixed' ? d.language : p.language
      if (lang === 'ar' || lang === 'en') { if (!filters.languages.includes(lang)) return [] }
      if (!filters.includeUnknownDates && d.publishedAt === null) return []
      const score = overlapScore(q, new Set(tokenize(p.text)))
      return score ? [{ p, d, score }] : []
    })
    scored.sort((a, b) => b.score - a.score)
    return {
      results: scored.map((s, i) => ({ passage: s.p, document: s.d, rank: i + 1 })),
      partial: filters.scope === 'all',
      failedConnectors: filters.scope === 'all' ? ['demo-news-feed (timeout)'] : [],
    }
  },

  // Passages a user chose to keep as candidate evidence for this investigation.
  async listAttached(investigationId: string): Promise<string[]> {
    await wait(80)
    return [...(attached.get(investigationId) ?? [])]
  },
  async toggleAttached(investigationId: string, passageId: string): Promise<string[]> {
    await wait(150)
    const s = attached.get(investigationId) ?? new Set<string>()
    if (s.has(passageId)) s.delete(passageId)
    else s.add(passageId)
    attached.set(investigationId, s)
    return [...s]
  },

  async stats(): Promise<DatabaseStats> {
    await wait(80)
    return {
      documents: { mock: db.documents.filter((d) => d.investigationId === null).length },
      passages: db.passages.length,
      factChecks: { mock: db.factChecks.length },
      semanticIndex: { ready: false, passages: 0, factChecks: 0 },
    }
  },

  extractSlots(text: string): ContextSlots {
    return extractSlots(text)
  },

  // POST /fact-checks/search
  async searchFactChecks(claim: string, slots: ContextSlots): Promise<FactCheckMatch[]> {
    await wait(500)
    const q = expandQuery(tokenize(claim))
    return db.factChecks
      .map((f) => ({ f, score: overlapScore(q, new Set(tokenize(f.claim))) }))
      .filter((x) => x.score >= 0.6)
      .sort((a, b) => b.score - a.score)
      .map(({ f }) => {
        const comparison = compareSlots(slots, f.slots)
        const differs = comparison.some((c) => c.status === 'differs')
        // Same rule as core/nlp.py match_kind: nothing contradicts and an informative slot agrees.
        const informative = comparison.filter((c) => c.status === 'match' && c.slot !== 'negation').length
        return { factCheck: f, comparison, kind: !differs && informative >= 1 ? 'same_claim' : 'related_different' } as FactCheckMatch
      })
  },

  async detectSlots(text: string): Promise<ContextSlots> {
    return extractSlots(text)
  },
  async searchFactChecksWithOverrides(claim: string, overrides: SlotOverrides): Promise<FactCheckMatch[]> {
    return this.searchFactChecks(claim, { ...extractSlots(claim), ...overrides })
  },

  // F03 needs the generator and the database: the mock says so instead of inventing summaries or claims.
  async generatorStatus(): Promise<GeneratorStatus> {
    return { backend: 'mock', model: '', available: false, reason: 'disabled' }
  },
  async startSummaryRun(_id: string, _versionId: string): Promise<SummaryRun> { throw new ApiError(501, 'needs_backend') },
  async listSummaryRuns(_id: string, _versionId?: string): Promise<SummaryRun[]> { return [] },
  async cancelSummaryRun(_id: string, _runId: string): Promise<SummaryRun> { throw new ApiError(501, 'needs_backend') },
  async listClaims(_id: string): Promise<Claim[]> { return [] },
  async createClaim(_id: string, _text: string, _note?: string): Promise<Claim> { throw new ApiError(501, 'needs_backend') },
  async updateClaim(_id: string, _claimId: string, _patch: ClaimPatch): Promise<Claim> { throw new ApiError(501, 'needs_backend') },
  async listClaimRevisions(_id: string, _claimId: string): Promise<ClaimRevision[]> { return [] },
  async runPriorChecks(_id: string, _claimId: string, _revision: number): Promise<PriorCheckRun> { throw new ApiError(501, 'needs_backend') },
  async listPriorCheckRuns(_id: string, _claimId: string): Promise<PriorCheckRun[]> { return [] },

  // F05/F06/social need the database, the embedding model and (for social) the provider key.
  async startAssessment(_id: string, _claimId: string, _revision: number, _questions?: string[], _reviewQuestions = false): Promise<AssessmentRun> { throw new ApiError(501, 'needs_backend') },
  async resumeAssessment(_id: string, _runId: string, _revision: number, _questions: string[]): Promise<AssessmentRun> { throw new ApiError(501, 'needs_backend') },
  async listAssessments(_id: string, _claimId: string): Promise<AssessmentRun[]> { return [] },
  async cancelAssessment(_id: string, _runId: string): Promise<AssessmentRun> { throw new ApiError(501, 'needs_backend') },
  async decideEvidence(_id: string, _runId: string, _evidenceId: string, _decision: 'accepted' | 'rejected' | null): Promise<AssessmentRun> { throw new ApiError(501, 'needs_backend') },
  async addConclusion(_id: string, _claimId: string, _body: { revision: number; runId: string | null; label: HumanLabel; rationale: string; reviewer?: string }): Promise<Conclusion> { throw new ApiError(501, 'needs_backend') },
  async listConclusions(_id: string, _claimId: string): Promise<Conclusion[]> { return [] },
  async startComparison(_id: string, _body: ComparisonInput): Promise<ComparisonRun> { throw new ApiError(501, 'needs_backend') },
  async listComparisons(_id: string): Promise<ComparisonRun[]> { return [] },
  async getComparison(_id: string, _runId: string): Promise<ComparisonRun> { throw new ApiError(501, 'needs_backend') },
  async noteComparison(_id: string, _runId: string, _note: string, _reviewed: boolean): Promise<ComparisonRun> { throw new ApiError(501, 'needs_backend') },
  async socialConnectors(): Promise<{ connectors: SocialConnector[]; spentTodayUsd: number; dailyCapUsd: number }> { return { connectors: [], spentTodayUsd: 0, dailyCapUsd: 0 } },
  async planSocialQueries(_text: string, _purpose: string, _languages: Array<'ar' | 'en'>, _since?: string | null, _until?: string | null): Promise<SocialQuery[]> { return [] },
  async startSocialSearch(_id: string, _body: SocialSearchInput): Promise<SocialRun> { throw new ApiError(501, 'needs_backend') },
  async listSocialSearches(_id: string, _purpose?: string): Promise<SocialRun[]> { return [] },
  async getSocialSearch(_id: string, _runId: string): Promise<SocialRun> { throw new ApiError(501, 'needs_backend') },
  async importSocialPost(_id: string, _runId: string, _postId: string, _role: string): Promise<DocumentVersion> { throw new ApiError(501, 'needs_backend') },
  async deleteSocialSearch(_id: string, _runId: string): Promise<{ deleted: string; posts: number; analyses: number }> { throw new ApiError(501, 'needs_backend') },
  // F07 needs the backend: the provider key, the sentiment model and the local LLM.
  async reactionModels(): Promise<ReactionModels> { throw new ApiError(501, 'needs_backend') },
  async listReactionTargets(_id: string): Promise<ReactionTarget[]> { return [] },
  async startReactionCollection(_id: string, _body: ReactionCollectionInput): Promise<{ target: ReactionTarget; collection: SocialRun; analysis: ReactionAnalysis }> { throw new ApiError(501, 'needs_backend') },
  async listReactionAnalyses(_id: string): Promise<ReactionAnalysis[]> { return [] },
  async getReactionAnalysis(_id: string, _analysisId: string): Promise<ReactionAnalysis> { throw new ApiError(501, 'needs_backend') },
  async reanalyseReactions(_id: string, _targetId: string, _collectionRunId: string): Promise<ReactionAnalysis> { throw new ApiError(501, 'needs_backend') },
  async cancelReactionAnalysis(_id: string, _analysisId: string): Promise<ReactionAnalysis> { throw new ApiError(501, 'needs_backend') },
  async reviewReaction(_id: string, _analysisId: string, _postId: string, _field: 'sentiment' | 'stance', _label: string | null, _note: string): Promise<ReactionAnalysis> { throw new ApiError(501, 'needs_backend') },
}
