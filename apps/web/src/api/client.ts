// Single entry point for data. With VITE_API_URL set (see .env.development) the app talks to
// the FastAPI backend and the dataset database; without it, the in-browser mock is used.
import { ApiError, mockApi } from './mock/server'
import type {
  ContextSlots, DatabaseStats, DocumentVersion, FactCheckMatch, Investigation, Job, Passage,
  SearchFilters, SearchResponse, SubmitInput,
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
}

export const api = API_BASE ? httpApi : mockApi
export const usingMock = !API_BASE

/** URL of the stored original PDF, opened at a physical page (browser PDF viewer). */
export function originalFileUrl(versionId: string, investigationId: string, page?: number | null) {
  if (!API_BASE) return null
  return `${API_BASE}/document-versions/${versionId}/file${q({ investigationId })}${page ? `#page=${page}` : ''}`
}
