// Shapes follow docs/architecture (Stage 01–05 contracts) and match apps/api/main.py.

export type Lang = 'ar' | 'en' | 'mixed' | 'unknown'
export type SourceRole = 'claim_source' | 'candidate_evidence' | 'previous_check' | 'reaction'
export type Origin = 'user_upload' | 'url_fetch' | 'pasted_text' | 'dataset'

export interface Investigation {
  id: string
  title: string
  updatedAt: string
  documentCount: number
  revision: number
  notes: string
}

export type JobState = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled'
/** Domain outcome — kept separate from execution state (audit finding A11). */
export type JobOutcome = 'ok' | 'partial' | 'unsupported' | 'rejected' | 'source_error'

export interface Job {
  id: string
  investigationId: string
  inputKind: 'text' | 'url' | 'pdf'
  label: string
  state: JobState
  progress: number
  outcome?: JobOutcome | null
  /** i18n key under `jobs.msg.*` */
  messageKey?: string | null
  documentId?: string | null
  createdAt: string
}

export interface DocumentVersion {
  id: string
  documentId: string
  investigationId: string | null // null = shared public index
  title: string
  outlet: string
  sourceRole: SourceRole
  origin: Origin
  language: Lang
  canonicalUrl?: string | null
  fileName?: string | null
  pageCount?: number | null
  /** Unknown dates stay unknown — never guessed. */
  publishedAt: string | null
  retrievedAt: string
  version: number
  originalText: string
  /** Source dataset for the shared index (AraStance, AraFacts, AVeriTeC…); null for user content. */
  dataset?: string | null
  /** True when the extraction is a mock placeholder (no backend yet). */
  placeholder?: boolean
}

export interface Passage {
  id: string
  versionId: string
  /** One-based physical PDF page; null for web/text sources. */
  page: number | null
  paragraph: number
  charStart: number
  charEnd: number
  text: string
  normalizedText: string
  language: Lang
}

export type SubmitInput =
  | { kind: 'text'; text: string; title?: string }
  | { kind: 'url'; url: string }
  | { kind: 'pdf'; file: File }

export interface SearchFilters {
  languages: Array<'ar' | 'en'>
  includeUnknownDates: boolean
  scope: 'investigation' | 'all'
}

export interface SearchResult {
  passage: Passage
  document: DocumentVersion
  rank: number
  /** Why it matched: keyword (BM25) rank and/or semantic cosine. */
  signals?: { keywordRank: number | null; semanticScore: number | null }
}

export interface SearchResponse {
  results: SearchResult[]
  partial: boolean
  failedConnectors: string[]
}

export interface ContextSlots {
  date: string | null
  quantity: string | null
  /** Every non-date number found, so a quantity is compared against all of them. */
  quantities?: string[]
  entity: string | null
  /** Every entity found (gazetteer; a city also yields its country). Server-side only. */
  entities?: string[] | null
  negation: boolean
  modality: 'asserted' | 'hedged' | 'reported'
}

/** Slots the user changed; the server detects the rest. */
export type SlotOverrides = Partial<Pick<ContextSlots, 'date' | 'quantity' | 'entity' | 'negation' | 'modality'>>

export interface FactCheck {
  id: string
  claim: string
  /** English translation supplied by the dataset (SemEval), if any. */
  claimEn?: string | null
  language: 'ar' | 'en'
  publisher: string
  publishedAt: string | null
  /** When the claim was made (AVeriTeC), as opposed to when it was checked. */
  claimDate?: string | null
  dataset?: string
  /** Publisher's own wording — always shown as is. */
  verdictOriginal: string
  /** Internal label for filtering only (null = no verdict in the dataset; 'other' = unmapped wording). */
  verdictLabel?: VerdictLabel | null
  url: string
  slots: ContextSlots
}

export type VerdictLabel = 'false' | 'misleading' | 'mixed' | 'true' | 'unproven' | 'satire' | 'other'

export type SlotKey = 'date' | 'quantity' | 'entity' | 'negation' | 'modality'

export interface SlotComparison {
  slot: SlotKey
  ours: string
  theirs: string
  status: 'match' | 'differs' | 'unknown'
}

export interface FactCheckMatch {
  factCheck: FactCheck
  kind: 'same_claim' | 'related_different'
  comparison: SlotComparison[]
  /** Cosine similarity of claim embeddings, when the semantic index is available. */
  similarity?: number | null
}

export interface DatabaseStats {
  documents: Record<string, number>
  passages: number
  factChecks: Record<string, number>
  semanticIndex: { ready: boolean; passages: number; factChecks: number }
}

// ------------------------------------------------------------------ F03 summaries and claims

export interface GeneratorStatus {
  backend: string
  model: string
  available: boolean
  reason: 'ok' | 'model_not_pulled' | 'unreachable' | 'disabled' | string
}

export interface Citation {
  passageId: string
  page: number | null
  paragraph: number
}

export interface SummaryStatement {
  text: string
  language: Lang
  citations: Citation[]
  /** Numbers in the statement that occur in none of the cited passages. */
  numbersNotInSource: string[]
}

export interface SummaryRun {
  id: string
  investigationId: string
  versionId: string
  state: JobState
  progress: number
  outcome: 'ok' | 'partial' | 'unsupported' | 'error' | null
  /** i18n key under `claims.msg.*` */
  messageKey: string | null
  method: 'llm' | 'extractive' | 'mixed'
  model: string | null
  promptVersion: string
  summary: SummaryStatement[]
  stats: {
    chunks?: number; chunksTotal?: number; charsCovered?: number; charsTotal?: number
    claimsProposed?: number; claimsDuplicate?: number; claimsDropped?: number; statementsDropped?: number
    rewritesRejected?: number; fallbackChunks?: number; outputTokens?: number; latencyMs?: number; errors?: string[]
  }
  createdAt: string
  updatedAt: string
}

export type ClaimStatus = 'proposed' | 'selected' | 'rejected'
export type ClaimKind = 'factual' | 'opinion' | 'unverifiable'

export interface Claim {
  id: string
  investigationId: string
  origin: 'extracted' | 'direct'
  runId: string | null
  kind: ClaimKind
  /** Optimistic-lock counter; send it back with every edit. */
  revision: number
  text: string
  language: Lang
  slots: ContextSlots
  status: ClaimStatus
  lastAuthor: 'ai' | 'user'
  source: null | {
    versionId: string
    documentTitle: string | null
    passageId: string
    page: number | null
    charStart: number
    charEnd: number
    /** Exact source text the claim was proposed from. */
    quote: string
  }
  grounding: { quoteMatch?: 'exact' | 'normalized' | 'fuzzy'; addedTerms?: string[]; rewriteRejected?: boolean }
  priorChecks: null | { runId: string; outcome: PriorCheckOutcome; claimRevision: number; createdAt: string; count: number; stale: boolean }
  createdAt: string
  updatedAt: string
}

export interface ClaimRevision {
  revision: number
  text: string
  language: Lang
  slots: ContextSlots
  status: ClaimStatus
  author: 'ai' | 'user'
  /** e.g. "proposed", "created", "text", "slots", "status:selected", "kind:opinion", "note" */
  change: string
  note: string
  createdAt: string
}

export interface ClaimPatch {
  revision: number
  text?: string
  slots?: SlotOverrides
  status?: ClaimStatus
  kind?: ClaimKind
  note?: string
}

export type PriorCheckOutcome = 'same_claim_found' | 'related_only' | 'no_match'

export interface PriorCheckRun {
  id: string
  claimId: string
  claimRevision: number
  outcome: PriorCheckOutcome
  matches: FactCheckMatch[]
  createdAt: string
  /** The claim's text or slots changed since this run. */
  stale: boolean
}
