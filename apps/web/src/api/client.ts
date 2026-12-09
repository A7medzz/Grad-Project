// Single entry point for data. With VITE_API_URL set (see .env.development) the app talks to
// the FastAPI backend and the dataset database; without it, the in-browser mock is used.
import { ApiError, mockApi } from './mock/server'
import type {
  AssessmentRun, Claim, ClaimPatch, ClaimRevision, ComparisonRun, Conclusion, ContextSlots, DatabaseStats, DocumentVersion,
  FactCheckMatch, GeneratorStatus, HumanLabel, Investigation, Job, Passage, PriorCheckRun, SearchFilters, SearchResponse,
  SlotOverrides, SocialConnector, SocialQuery, SocialRun, SocialSearchInput, SubmitInput, SummaryRun,
  ComparisonInput, ReactionAnalysis, ReactionCollectionInput, ReactionModels, ReactionTarget,
} from './types'

export { ApiError }

export const API_BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '')

async function http<T>(method: string, path: string, body?: unknown): Promise<T> {
  const isForm = body instanceof FormData
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      credentials: 'include',
      headers: isForm || body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: isForm ? body : body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'network')
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new ApiError(res.status, err.code ?? 'http_error')
  }
  return (res.status === 204 ? undefined : res.json()) as Promise<T>
}

const q = (params: Record<string, string | undefined>) => {
  const s = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as Array<[string, string]>).toString()
  return s ? `?${s}` : ''
}

const httpApi: typeof mockApi = {
  listInvestigations: () => http<Investigation[]>('GET', '/investigations'),
  getInvestigation: (id) => http<Investigation>('GET', `/investigations/${id}`),
  createInvestigation: (title) => http<Investigation>('POST', '/investigations', { title }),
  updateInvestigation: (id, patch) => http<Investigation>('PATCH', `/investigations/${id}`, patch),
  submitDocument: (id, input: SubmitInput) => {
    if (input.kind === 'pdf') {
      const fd = new FormData()
      fd.append('kind', 'pdf')
      fd.append('file', input.file)
      return http<Job>('POST', `/investigations/${id}/documents`, fd)
    }
    return http<Job>('POST', `/investigations/${id}/documents`, input)
  },
  listJobs: (id) => http<Job[]>('GET', `/investigations/${id}/jobs`),
  cancelJob: (jobId) => http<Job>('POST', `/jobs/${jobId}/cancel`),
  retryJob: (jobId) => http<Job>('POST', `/jobs/${jobId}/retry`),
  listDocuments: (id) => http<DocumentVersion[]>('GET', `/investigations/${id}/documents`),
  listPassages: (versionId, investigationId?: string) =>
    http<Passage[]>('GET', `/document-versions/${versionId}/passages${q({ investigationId })}`),
  search: (id, query, filters: SearchFilters) => http<SearchResponse>('POST', '/search', { investigationId: id, query, filters }),
  listAttached: (id) => http<string[]>('GET', `/investigations/${id}/evidence`),
  toggleAttached: (id, passageId) => http<string[]>('POST', `/investigations/${id}/evidence/toggle`, { passageId }),
  // The preview runs locally (same rules as core/nlp.py); the server recomputes for matching.
  extractSlots: (text: string): ContextSlots => mockApi.extractSlots(text),
  searchFactChecks: (claim, slots) => http<FactCheckMatch[]>('POST', '/fact-checks/search', { claim, slots }),
  stats: () => http<DatabaseStats>('GET', '/stats'),
  // Server-detected slots (gazetteer, scaled numbers) and override-only matching.
  detectSlots: (text: string) => http<ContextSlots>('POST', '/slots', { text }),
  searchFactChecksWithOverrides: (claim: string, overrides: SlotOverrides) =>
    http<FactCheckMatch[]>('POST', '/fact-checks/search', { claim, overrides }),
  // F03
  generatorStatus: () => http<GeneratorStatus>('GET', '/generator'),
  startSummaryRun: (id: string, versionId: string) => http<SummaryRun>('POST', `/investigations/${id}/documents/${versionId}/summary-runs`),
  listSummaryRuns: (id: string, versionId?: string) => http<SummaryRun[]>('GET', `/investigations/${id}/summary-runs${q({ versionId })}`),
  cancelSummaryRun: (id: string, runId: string) => http<SummaryRun>('POST', `/investigations/${id}/summary-runs/${runId}/cancel`),
  listClaims: (id: string) => http<Claim[]>('GET', `/investigations/${id}/claims`),
  createClaim: (id: string, text: string, note?: string) => http<Claim>('POST', `/investigations/${id}/claims`, { text, note: note ?? '' }),
  updateClaim: (id: string, claimId: string, patch: ClaimPatch) => http<Claim>('PATCH', `/investigations/${id}/claims/${claimId}`, patch),
  listClaimRevisions: (id: string, claimId: string) => http<ClaimRevision[]>('GET', `/investigations/${id}/claims/${claimId}/revisions`),
  runPriorChecks: (id: string, claimId: string, revision: number) =>
    http<PriorCheckRun>('POST', `/investigations/${id}/claims/${claimId}/prior-check-runs`, { revision }),
  listPriorCheckRuns: (id: string, claimId: string) => http<PriorCheckRun[]>('GET', `/investigations/${id}/claims/${claimId}/prior-check-runs`),
  // F05
  startAssessment: (id: string, claimId: string, revision: number, questions?: string[], reviewQuestions = false) =>
    http<AssessmentRun>('POST', `/investigations/${id}/claims/${claimId}/assessment-runs`, { revision, questions: questions?.length ? questions : null, reviewQuestions }),
  resumeAssessment: (id: string, runId: string, revision: number, questions: string[]) =>
    http<AssessmentRun>('POST', `/investigations/${id}/assessment-runs/${runId}/resume`, { revision, questions }),
  listAssessments: (id: string, claimId: string) => http<AssessmentRun[]>('GET', `/investigations/${id}/claims/${claimId}/assessment-runs`),
  cancelAssessment: (id: string, runId: string) => http<AssessmentRun>('POST', `/investigations/${id}/assessment-runs/${runId}/cancel`),
  // Passage ids contain "#": always encoded, or the browser would treat the rest as a fragment.
  decideEvidence: (id: string, runId: string, evidenceId: string, decision: 'accepted' | 'rejected' | null) =>
    http<AssessmentRun>('PUT', `/investigations/${id}/assessment-runs/${runId}/evidence/${encodeURIComponent(evidenceId)}`, { decision }),
  addConclusion: (id: string, claimId: string, body: { revision: number; runId: string | null; label: HumanLabel; rationale: string; reviewer?: string }) =>
    http<Conclusion>('POST', `/investigations/${id}/claims/${claimId}/conclusions`, body),
  listConclusions: (id: string, claimId: string) => http<Conclusion[]>('GET', `/investigations/${id}/claims/${claimId}/conclusions`),
  // F06
  startComparison: (id: string, body: ComparisonInput) =>
    http<ComparisonRun>('POST', `/investigations/${id}/comparisons`, body),
  listComparisons: (id: string) => http<ComparisonRun[]>('GET', `/investigations/${id}/comparisons`),
  getComparison: (id: string, runId: string) => http<ComparisonRun>('GET', `/investigations/${id}/comparisons/${runId}`),
  noteComparison: (id: string, runId: string, note: string, reviewed: boolean) =>
    http<ComparisonRun>('PATCH', `/investigations/${id}/comparisons/${runId}`, { note, reviewed }),
  // Social connectors (F05 leads, F06 coverage, F07 reaction collection)
  socialConnectors: () => http<{ connectors: SocialConnector[]; spentTodayUsd: number; dailyCapUsd: number }>('GET', '/social/connectors'),
  planSocialQueries: (text: string, purpose: string, languages: Array<'ar' | 'en'>, since?: string | null, until?: string | null) =>
    http<SocialQuery[]>('POST', '/social/query-plan', { text, purpose, languages, since: since || null, until: until || null }),
  startSocialSearch: (id: string, body: SocialSearchInput) => http<SocialRun>('POST', `/investigations/${id}/social-searches`, body),
  listSocialSearches: (id: string, purpose?: string) => http<SocialRun[]>('GET', `/investigations/${id}/social-searches${q({ purpose })}`),
  getSocialSearch: (id: string, runId: string) => http<SocialRun>('GET', `/investigations/${id}/social-searches/${runId}`),
  importSocialPost: (id: string, runId: string, postId: string, role: string) =>
    http<DocumentVersion>('POST', `/investigations/${id}/social-searches/${runId}/posts/${encodeURIComponent(postId)}/import`, { role }),
  deleteSocialSearch: (id: string, runId: string) =>
    http<{ deleted: string; posts: number; analyses: number }>('DELETE', `/investigations/${id}/social-searches/${runId}`),
  // F07 audience reactions
  reactionModels: () => http<ReactionModels>('GET', '/reactions/models'),
  listReactionTargets: (id: string) => http<ReactionTarget[]>('GET', `/investigations/${id}/reaction-targets`),
  startReactionCollection: (id: string, body: ReactionCollectionInput) =>
    http<{ target: ReactionTarget; collection: SocialRun; analysis: ReactionAnalysis }>('POST', `/investigations/${id}/reaction-collections`, body),
  listReactionAnalyses: (id: string) => http<ReactionAnalysis[]>('GET', `/investigations/${id}/reaction-analyses`),
  getReactionAnalysis: (id: string, analysisId: string) => http<ReactionAnalysis>('GET', `/investigations/${id}/reaction-analyses/${analysisId}`),
  reanalyseReactions: (id: string, targetId: string, collectionRunId: string) =>
    http<ReactionAnalysis>('POST', `/investigations/${id}/reaction-analyses`, { targetId, collectionRunId }),
  cancelReactionAnalysis: (id: string, analysisId: string) => http<ReactionAnalysis>('POST', `/investigations/${id}/reaction-analyses/${analysisId}/cancel`),
  reviewReaction: (id: string, analysisId: string, postId: string, field: 'sentiment' | 'stance', label: string | null, note: string) =>
    http<ReactionAnalysis>('PUT', `/investigations/${id}/reaction-analyses/${analysisId}/posts/${encodeURIComponent(postId)}/review`, { field, label, note }),
}

export const api = API_BASE ? httpApi : mockApi
export const usingMock = !API_BASE

/** URL of the stored original PDF, opened at a physical page (browser PDF viewer). */
export function originalFileUrl(versionId: string, investigationId: string, page?: number | null) {
  if (!API_BASE) return null
  return `${API_BASE}/document-versions/${versionId}/file${q({ investigationId })}${page ? `#page=${page}` : ''}`
}
