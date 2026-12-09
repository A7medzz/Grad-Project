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

/** What the user may do with a previous check (core/nlp.py match_relation). */
export type MatchRelation = 'same_claim' | 'different_details' | 'same_topic' | 'loosely_related'

export interface FactCheckMatch {
  factCheck: FactCheck
  /** Binary decision kept for stored runs and evaluation. */
  kind: 'same_claim' | 'related_different'
  /** Display grouping; absent in runs saved before it existed (derive with relationOf). */
  relation?: MatchRelation
  comparison: SlotComparison[]
  /** Cosine similarity of claim embeddings, when the semantic index is available. */
  similarity?: number | null
  /** Share of the claim's content words found in the checked claim. */
  termOverlap?: number | null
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

// ------------------------------------------------------------------ F05 evidence-assisted assessment
export type EvidenceRelation = 'supports' | 'contradicts' | 'not_established' | 'not_relevant'
export type AssessmentLabel = 'supported' | 'refuted' | 'conflicting' | 'insufficient'
export type HumanLabel = AssessmentLabel | 'unresolved'

export interface Question { text: string; aspect: string; variants?: Array<{ language: 'ar' | 'en'; text: string }> }

export interface EvidenceItem {
  id: string
  ref: string
  versionId: string
  page: number | null
  paragraph: number
  text: string
  language: Lang
  title: string
  outlet: string
  url: string | null
  publishedAt: string | null
  dataset: string | null
  sourceRole: SourceRole
  origin: 'retrieved' | 'attached'
  questions: number[]
  sentence: { text: string; start: number; end: number }
  similarity: number | null
  relation: EvidenceRelation
  reason: string
  comparison: SlotComparison[]
  modelRelation: EvidenceRelation | null
  modelQuote: { text: string; start: number; end: number; match: string } | null
  modelReason: string | null
  disagreement: boolean
  effective?: EvidenceRelation
  dupGroup?: string
}

export interface Sufficiency {
  evidenceUsed: number
  relevant: number
  rejectedByUser: number
  supporting: number
  contradicting: number
  unsettled: number
  sourceGroups: number
  supportingGroups: number
  contradictingGroups: number
  groups: Array<{ key: string; evidence: string[] }>
  questions: Array<{ question: number; answered: boolean; status?: 'answered' | 'addressed' | 'unanswered'; evidence: string[]; addressedBy?: string[] }>
  outdated: string[]
  copiedGroups: string[]
  gaps: string[]
  rule: string
}

export interface ExplanationStatement { text: string; citations: string[]; numbersNotInSource?: string[]; citesOnlyUnsettled?: boolean; author: 'model' | 'template' }

export interface AssessmentRun {
  id: string
  investigationId: string
  claimId: string
  claimRevision: number
  state: JobState | 'paused'
  progress: number
  outcome: 'ok' | 'partial' | 'insufficient_evidence' | 'error' | null
  messageKey: string | null
  method: 'llm' | 'llm_partial' | 'heuristic' | 'heuristic_fallback'
  model: string | null
  questions: Question[]
  evidence: EvidenceItem[]
  sufficiency: Partial<Sufficiency>
  label: AssessmentLabel | null
  explanation: ExplanationStatement[]
  decisions: Record<string, 'accepted' | 'rejected'>
  prior: null | { runId: string; outcome: PriorCheckOutcome; claimRevision: number; sameClaim: Array<{ publisher: string; verdict: string; url: string; publishedAt: string | null }> }
  socialRunId: string | null
  config: Record<string, unknown>
  reviewQuestions?: boolean
  questionMethod?: string | null
  decisionLog?: Array<{ evidence: string; decision: 'accepted' | 'rejected' | null; at: string; source: string }>
  inherited?: Record<string, string>
  missingVersions?: string[]
  stale: boolean
  createdAt: string
  updatedAt: string
}

export interface Conclusion {
  id: string
  claimId: string
  claimRevision: number
  runId: string | null
  label: HumanLabel
  rationale: string
  reviewer: string
  evidence: Array<{ id: string; versionId: string; relation: EvidenceRelation }>
  createdAt: string
  supersededBy: string | null
  stale: boolean
}

// ------------------------------------------------------------------ F06 same-event comparison
export type EventStatus = 'same_event' | 'uncertain' | 'different_event' | 'too_little_text'

export interface ComparedArticle {
  index: number
  label: string
  versionId: string
  title: string
  outlet: string
  language: Lang
  url: string | null
  publishedAt: string | null
  dataset: string | null
  origin: Origin
  chars: number
  eventCheck: {
    status: EventStatus
    similarity: number | null
    termOverlap: number
    sharedEntities: string[]
    articleEntities: string[]
    eventDate: string | null
    articleDates: string[]
    publishedAt: string | null
    window: 'inside' | 'outside' | 'unknown' | 'no_window'
    /** The user's decision for this run (overrides the automatic check), and whether the article was compared. */
    userDecision?: EventDecision | null
    used?: boolean
  }
}

export type EventDecision = 'include' | 'exclude'

export interface ComparedFact {
  id: string
  doc: number
  passageId: string
  page: number | null
  paragraph: number
  start: number
  end: number
  text: string
  language: Lang
  slots: Partial<ContextSlots>
  attributed: boolean
  position: number
  lead: boolean
}

export interface AlignedGroup {
  id: string
  facts: string[]
  articles: number[]
  minSimilarity: number | null
  status: 'agrees' | 'differs'
  differences: Array<{ slot: SlotKey; a: string; b: string; aValue: string; bValue: string }>
  timing?: 'different_days' | 'same_day' | 'unknown'
}

export interface ComparisonResult {
  articles: ComparedArticle[]
  facts: ComparedFact[]
  aligned: AlignedGroup[]
  singleSource: Array<{ id: string; fact: string; article: number; weight: number; lead: boolean }>
  emphasis: Array<{ article: number; facts: number; leadFacts: string[]; leadShared: number; leadOnlyHere: number; attributed: number; numbers: number; onlyHere: number }>
  summary: Array<{ text: string; citations: string[]; author: 'model' | 'template' }>
  counts: { articles: number; usable: number; facts: number; aligned: number; agree: number; differ: number; singleSource: number }
  limitations: string[]
}

export interface ComparisonRun {
  id: string
  investigationId: string
  event: string
  windowStart: string | null
  windowEnd: string | null
  versionIds: string[]
  state: JobState
  progress: number
  outcome: 'ok' | 'partial' | 'insufficient_material' | 'nothing_aligned' | 'error' | null
  messageKey: string | null
  method: string
  model: string | null
  result: Partial<ComparisonResult>
  note: string
  reviewedAt: string | null
  stale?: boolean
  eventDecisions?: Record<string, EventDecision>
  basedOn?: string | null
  createdAt: string
  updatedAt: string
}

export interface ComparisonInput {
  event: string
  versionIds: string[]
  windowStart?: string | null
  windowEnd?: string | null
  eventDecisions?: Record<string, EventDecision>
  basedOn?: string | null
}

// ------------------------------------------------------------------ social connectors (F05 leads, F06 coverage, F07 reactions)
export type SocialPurpose = 'evidence' | 'coverage' | 'reactions'

export interface SocialConnector {
  name: string
  platform: string
  label: string
  enabled: boolean
  reason: string
  capabilities: Record<string, boolean>
  pricing: { usdPer1000Posts: number; minUsdPerCall: number; source: string }
  caps: { maxPostsPerRun: number; maxCallsPerRun: number; dailyUsd: number }
  terms: string
}

export interface SocialQuery { q: string; language?: 'ar' | 'en' | null; kind?: string; note?: string }

export interface SocialPost {
  id: string
  platform: string
  url: string | null
  text: string
  language: Lang
  createdAt: string | null
  retrievedAt: string
  author: { handle: string | null; name: string | null; verified: boolean; followers: number | null }
  metrics: { likeCount?: number | null; retweetCount?: number | null; replyCount?: number | null; quoteCount?: number | null; viewCount?: number | null }
  isReply: boolean
  parentId: string | null
  quoted: { id: string; text: string | null; author: string | null; url: string | null } | null
  contextOf: string | null
  query: string | null
  relevance: number | null
  status: 'eligible' | 'duplicate' | 'unrelated' | 'excluded'
  statusReason: string | null
  duplicateOf: string | null
  importedVersionId: string | null
}

export interface SocialRun {
  id: string
  investigationId: string
  purpose: SocialPurpose
  connector: string
  targetText: string
  queries: SocialQuery[]
  languages: string[]
  since: string | null
  until: string | null
  maxPosts: number
  includeContext: boolean
  state: JobState
  outcome: 'ok' | 'partial' | 'no_results' | 'unavailable' | 'error' | null
  messageKey: string | null
  counts: Partial<Record<'retrieved' | 'context' | 'retweetsSkipped' | 'duplicates' | 'unrelated' | 'eligible' | 'queries' | 'queriesFailed', number>> & { capReached?: boolean }
  cost: { calls?: number; credits?: number; usd?: number }
  errors: Array<{ stage: string; code: string; query?: string }>
  posts?: SocialPost[]
  createdAt: string
  updatedAt: string
}

export interface SocialSearchInput {
  purpose: SocialPurpose
  targetText: string
  queries?: SocialQuery[]
  languages?: Array<'ar' | 'en'>
  since?: string | null
  until?: string | null
  maxPosts?: number
  includeContext?: boolean
}

// ------------------------------------------------------------------ F07 audience reactions
export type Sentiment = 'positive' | 'neutral' | 'negative' | 'mixed'
export type Stance = 'support' | 'oppose' | 'no_clear_position'
export type StanceReviewLabel = Stance | 'off_target'

export interface ReactionTarget {
  id: string
  investigationId: string
  revision: number
  decision: string
  context: string
  entities: string[]
  language: Lang
  revisions: Array<{ revision: number; decision: string; context: string; entities: string[]; language: Lang; createdAt: string }>
  createdAt: string
  updatedAt: string
}

export interface Distribution<L extends string> { n: number; counts: Record<L, number>; shares: Record<L, number | null> }

export interface ReactionAggregates {
  counts: {
    retrieved: number; stored: number; retweetsSkipped: number; duplicates: number; unrelated: number; excluded: number
    eligible: number; analysed: number; reviewed: number
    sentiment: Record<'classified' | 'uncertain' | 'unavailable', number>
    stance: Record<'classified' | 'uncertain' | 'off_target' | 'failed' | 'skipped_cap' | 'unavailable', number>
  }
  reconciled: boolean
  adequate: boolean
  minSample: number
  sentiment: { model: Distribution<Sentiment>; effective: Distribution<Sentiment> }
  stance: { model: Distribution<Stance>; effective: Distribution<Stance> }
  stanceByLanguage: Record<string, Distribution<Stance>>
  sentimentByStance: Record<Sentiment, Record<Stance, number>>
  flags: Record<'conditional' | 'sarcasm' | 'question' | 'missingParent', number>
  window: { since: string | null; until: string | null }
  source: string | null
}

export interface ReasonGroup {
  id: string
  label: string
  language: Lang
  posts: string[]
  phrases: string[]
  examples: Array<{ post: string; phrase: string; evidence: string | null }>
  byStance: Record<Stance | 'off_target' | 'uncertain', number>
  share: number | null
}

export interface ReactionReview { id: string; label: string | null; note: string; reviewer: string; createdAt: string }

export interface ReactionPost extends SocialPost {
  prediction: {
    sentiment: Sentiment | 'uncertain' | null
    sentimentScores: Record<'negative' | 'neutral' | 'positive', number> | null
    sentimentStatus: 'classified' | 'uncertain' | 'unavailable'
    stance: Stance | 'uncertain' | 'off_target' | null
    stanceRaw: string | null
    stanceConfidence: number | null
    stanceStatus: 'classified' | 'uncertain' | 'off_target' | 'failed' | 'skipped_cap' | 'unavailable'
    abstainReason: 'low_confidence' | 'model_cannot_tell' | 'missing_context' | 'sarcasm_unclear' | null
    flags: Partial<Record<'conditional' | 'sarcasm' | 'question' | 'missingParent' | 'evidenceNotInPost' | 'reasonNotGrounded', boolean>>
    reasons: string[]
    evidence: string | null
  }
  review: { sentiment: ReactionReview | null; stance: ReactionReview | null }
}

export interface ReactionAnalysis {
  id: string
  investigationId: string
  targetId: string
  targetRevision: number
  target: { decision: string; context: string; entities: string[]; language: Lang }
  stale: boolean
  collectionRunId: string
  collection?: SocialRun
  state: JobState | 'waiting'
  progress: number
  outcome: 'ok' | 'partial' | 'inadequate_data' | 'no_posts' | 'collection_unavailable' | 'models_unavailable' | 'error' | null
  messageKey: string | null
  sentimentModel: string | null
  stanceModel: string | null
  promptVersion: string
  reasons: ReasonGroup[]
  positionedPosts: number
  errors: Array<{ stage: string; code: string; post?: string }>
  usage: { stanceCalls?: number; stanceFailures?: number; stanceLatencyMs?: number; sentimentMs?: number }
  config: { sentimentMin: number; mixedMin: number; stanceMinConfidence: number; reasonJoin: number; minSample: number; maxClassify: number }
  aggregates: ReactionAggregates
  posts?: ReactionPost[]
  createdAt: string
  updatedAt: string
}

export interface ReactionCollectionInput {
  decision: string
  context: string
  entities?: string[] | null
  targetId?: string | null
  revision?: number | null
  queries?: SocialQuery[] | null
  languages: Array<'ar' | 'en'>
  since?: string | null
  until?: string | null
  maxPosts: number
}

export interface ReactionModels {
  sentiment: { model: string; available: boolean; reason: string }
  stance: { backend: string; model: string; available: boolean; reason: string; promptVersion: string }
}
