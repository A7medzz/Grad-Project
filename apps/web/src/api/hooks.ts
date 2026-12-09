import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './client'
import type { ClaimPatch, ContextSlots, SearchFilters, SlotOverrides, SubmitInput } from './types'

export const qk = {
  investigations: ['investigations'] as const,
  investigation: (id: string) => ['investigations', id] as const,
  jobs: (id: string) => ['investigations', id, 'jobs'] as const,
  documents: (id: string) => ['investigations', id, 'documents'] as const,
  passages: (versionId: string) => ['passages', versionId] as const,
  attached: (id: string) => ['investigations', id, 'attached'] as const,
  claims: (id: string) => ['investigations', id, 'claims'] as const,
  runs: (id: string, versionId?: string) => ['investigations', id, 'summary-runs', versionId ?? ''] as const,
  revisions: (id: string, claimId: string) => ['investigations', id, 'claims', claimId, 'revisions'] as const,
  priorRuns: (id: string, claimId: string) => ['investigations', id, 'claims', claimId, 'prior-runs'] as const,
}

export const useInvestigations = () => useQuery({ queryKey: qk.investigations, queryFn: api.listInvestigations })

export const useInvestigation = (id: string) =>
  useQuery({ queryKey: qk.investigation(id), queryFn: () => api.getInvestigation(id) })

export function useCreateInvestigation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (title: string) => api.createInvestigation(title),
    onSuccess: () => qc.invalidateQueries({ queryKey: qk.investigations }),
  })
}

export function useUpdateInvestigation(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (patch: { title?: string; notes?: string; revision: number }) => api.updateInvestigation(id, patch),
    onSuccess: (inv) => {
      qc.setQueryData(qk.investigation(id), inv)
      qc.invalidateQueries({ queryKey: qk.investigations })
    },
  })
}

export function useJobs(investigationId: string) {
  const qc = useQueryClient()
  return useQuery({
    queryKey: qk.jobs(investigationId),
    queryFn: async () => {
      const jobs = await api.listJobs(investigationId)
      // A finished job may have produced a document — refresh the list and the sidebar counts.
      qc.invalidateQueries({ queryKey: qk.documents(investigationId) })
      qc.invalidateQueries({ queryKey: qk.investigations, exact: true })
      return jobs
    },
    // Poll while anything is in flight. The real API streams progress over SSE.
    refetchInterval: (q) => (q.state.data?.some((j) => j.state === 'running' || j.state === 'queued') ? 900 : false),
  })
}

export function useSubmitDocument(investigationId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (input: SubmitInput) => api.submitDocument(investigationId, input),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: qk.jobs(investigationId) })
      qc.invalidateQueries({ queryKey: qk.documents(investigationId) })
      qc.invalidateQueries({ queryKey: qk.investigations })
    },
  })
}

export function useJobAction(investigationId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ jobId, action }: { jobId: string; action: 'cancel' | 'retry' }) =>
      action === 'cancel' ? api.cancelJob(jobId) : api.retryJob(jobId),
    onSuccess: () => qc.invalidateQueries({ queryKey: qk.jobs(investigationId) }),
  })
}

export const useDocuments = (investigationId: string) =>
  useQuery({ queryKey: qk.documents(investigationId), queryFn: () => api.listDocuments(investigationId) })

export const usePassages = (versionId: string | undefined, investigationId?: string) =>
  useQuery({ queryKey: qk.passages(versionId ?? ''), queryFn: () => api.listPassages(versionId!, investigationId), enabled: !!versionId })

/** Dataset/database summary. Refreshes while the semantic index is still building. */
export const useStats = () =>
  useQuery({
    queryKey: ['stats'],
    queryFn: api.stats,
    retry: false,
    refetchInterval: (q) => (q.state.status === 'error' ? 5000 : q.state.data && !q.state.data.semanticIndex.ready ? 15000 : false),
  })

export function useSearch(investigationId: string) {
  return useMutation({
    mutationFn: ({ query, filters }: { query: string; filters: SearchFilters }) => api.search(investigationId, query, filters),
  })
}

export const useAttached = (investigationId: string) =>
  useQuery({ queryKey: qk.attached(investigationId), queryFn: () => api.listAttached(investigationId) })

export function useToggleAttached(investigationId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (passageId: string) => api.toggleAttached(investigationId, passageId),
    onSuccess: (ids) => qc.setQueryData(qk.attached(investigationId), ids),
  })
}

export function useFactCheckSearch() {
  return useMutation({
    mutationFn: ({ claim, slots }: { claim: string; slots: ContextSlots }) => api.searchFactChecks(claim, slots),
  })
}

/** Server-side slots for a claim (debounce the text before calling). */
export const useDetectedSlots = (text: string) =>
  useQuery({ queryKey: ['slots', text], queryFn: () => api.detectSlots(text), enabled: text.trim().length > 0, staleTime: Infinity })

export function useFactCheckSearchOverrides() {
  return useMutation({
    mutationFn: ({ claim, overrides }: { claim: string; overrides: SlotOverrides }) => api.searchFactChecksWithOverrides(claim, overrides),
  })
}

// ------------------------------------------------------------------ F03
export const useGenerator = () => useQuery({ queryKey: ['generator'], queryFn: api.generatorStatus, staleTime: 30_000, retry: false })

export function useSummaryRuns(investigationId: string, versionId?: string) {
  const qc = useQueryClient()
  return useQuery({
    queryKey: qk.runs(investigationId, versionId),
    queryFn: async () => {
      const runs = await api.listSummaryRuns(investigationId, versionId)
      // A finished run adds proposed claims.
      if (runs.some((r) => r.state === 'succeeded')) qc.invalidateQueries({ queryKey: qk.claims(investigationId) })
      return runs
    },
    enabled: !!versionId,
    refetchInterval: (q) => (q.state.data?.some((r) => r.state === 'running' || r.state === 'queued') ? 1500 : false),
  })
}

export function useStartSummaryRun(investigationId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (versionId: string) => api.startSummaryRun(investigationId, versionId),
    onSuccess: (run) => qc.invalidateQueries({ queryKey: qk.runs(investigationId, run.versionId) }),
  })
}

export function useCancelSummaryRun(investigationId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => api.cancelSummaryRun(investigationId, runId),
    onSuccess: (run) => qc.invalidateQueries({ queryKey: qk.runs(investigationId, run.versionId) }),
  })
}

export const useClaims = (investigationId: string) =>
  useQuery({ queryKey: qk.claims(investigationId), queryFn: () => api.listClaims(investigationId) })

export function useCreateClaim(investigationId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ text, note }: { text: string; note?: string }) => api.createClaim(investigationId, text, note),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: qk.claims(investigationId) })
      qc.invalidateQueries({ queryKey: qk.investigations })
    },
  })
}

export function useUpdateClaim(investigationId: string, claimId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (patch: ClaimPatch) => api.updateClaim(investigationId, claimId, patch),
    onSettled: () => {
      // On success the claim changed; on a 409 someone else changed it — either way reload.
      qc.invalidateQueries({ queryKey: qk.claims(investigationId) })
      qc.invalidateQueries({ queryKey: qk.revisions(investigationId, claimId) })
      qc.invalidateQueries({ queryKey: qk.priorRuns(investigationId, claimId) })
    },
  })
}

export const useClaimRevisions = (investigationId: string, claimId: string, enabled: boolean) =>
  useQuery({ queryKey: qk.revisions(investigationId, claimId), queryFn: () => api.listClaimRevisions(investigationId, claimId), enabled })

export const usePriorCheckRuns = (investigationId: string, claimId: string, enabled: boolean) =>
  useQuery({ queryKey: qk.priorRuns(investigationId, claimId), queryFn: () => api.listPriorCheckRuns(investigationId, claimId), enabled })

export function useRunPriorChecks(investigationId: string, claimId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (revision: number) => api.runPriorChecks(investigationId, claimId, revision),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: qk.priorRuns(investigationId, claimId) })
      qc.invalidateQueries({ queryKey: qk.claims(investigationId) })
    },
  })
}

// ------------------------------------------------------------------ F05
const busy = (s: string) => s === 'queued' || s === 'running'

export const useAssessments = (investigationId: string, claimId: string | undefined) =>
  useQuery({
    queryKey: ['investigations', investigationId, 'claims', claimId ?? '', 'assessments'],
    queryFn: () => api.listAssessments(investigationId, claimId!),
    enabled: !!claimId,
    refetchInterval: (q) => (q.state.data?.some((r) => busy(r.state)) ? 1200 : false),
  })

export function useStartAssessment(investigationId: string, claimId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ revision, questions, reviewQuestions }: { revision: number; questions?: string[]; reviewQuestions?: boolean }) =>
      api.startAssessment(investigationId, claimId, revision, questions, reviewQuestions),
    onSettled: () => qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'claims', claimId, 'assessments'] }),
  })
}

export function useResumeAssessment(investigationId: string, claimId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ runId, revision, questions }: { runId: string; revision: number; questions: string[] }) =>
      api.resumeAssessment(investigationId, runId, revision, questions),
    onSettled: () => qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'claims', claimId, 'assessments'] }),
  })
}

export function useCancelAssessment(investigationId: string, claimId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => api.cancelAssessment(investigationId, runId),
    onSettled: () => qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'claims', claimId, 'assessments'] }),
  })
}

export function useDecideEvidence(investigationId: string, claimId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ runId, evidenceId, decision }: { runId: string; evidenceId: string; decision: 'accepted' | 'rejected' | null }) =>
      api.decideEvidence(investigationId, runId, evidenceId, decision),
    onSettled: () => qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'claims', claimId, 'assessments'] }),
  })
}

export const useConclusions = (investigationId: string, claimId: string | undefined) =>
  useQuery({
    queryKey: ['investigations', investigationId, 'claims', claimId ?? '', 'conclusions'],
    queryFn: () => api.listConclusions(investigationId, claimId!),
    enabled: !!claimId,
  })

export function useAddConclusion(investigationId: string, claimId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Parameters<typeof api.addConclusion>[2]) => api.addConclusion(investigationId, claimId, body),
    onSettled: () => qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'claims', claimId, 'conclusions'] }),
  })
}

// ------------------------------------------------------------------ F06
export const useComparisons = (investigationId: string) =>
  useQuery({
    queryKey: ['investigations', investigationId, 'comparisons'],
    queryFn: () => api.listComparisons(investigationId),
    refetchInterval: (q) => (q.state.data?.some((r) => busy(r.state)) ? 1200 : false),
  })

export const useComparison = (investigationId: string, runId: string | undefined) =>
  useQuery({
    queryKey: ['investigations', investigationId, 'comparisons', runId ?? ''],
    queryFn: () => api.getComparison(investigationId, runId!),
    enabled: !!runId,
    refetchInterval: (q) => (q.state.data && busy(q.state.data.state) ? 1000 : false),
  })

export function useStartComparison(investigationId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Parameters<typeof api.startComparison>[1]) => api.startComparison(investigationId, body),
    onSettled: () => qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'comparisons'] }),
  })
}

export function useNoteComparison(investigationId: string, runId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ note, reviewed }: { note: string; reviewed: boolean }) => api.noteComparison(investigationId, runId, note, reviewed),
    onSuccess: (r) => qc.setQueryData(['investigations', investigationId, 'comparisons', runId], r),
  })
}

// ------------------------------------------------------------------ social connectors
export const useSocialConnectors = () => useQuery({ queryKey: ['social', 'connectors'], queryFn: api.socialConnectors, staleTime: 30_000, retry: false })

export const useSocialSearches = (investigationId: string, purpose?: string) =>
  useQuery({
    queryKey: ['investigations', investigationId, 'social', purpose ?? ''],
    queryFn: () => api.listSocialSearches(investigationId, purpose),
    refetchInterval: (q) => (q.state.data?.some((r) => busy(r.state)) ? 1500 : false),
  })

export const useSocialSearch = (investigationId: string, runId: string | undefined) =>
  useQuery({
    queryKey: ['investigations', investigationId, 'social-run', runId ?? ''],
    queryFn: () => api.getSocialSearch(investigationId, runId!),
    enabled: !!runId,
    refetchInterval: (q) => (q.state.data && busy(q.state.data.state) ? 1500 : false),
  })

export function useStartSocialSearch(investigationId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Parameters<typeof api.startSocialSearch>[1]) => api.startSocialSearch(investigationId, body),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'social'] })
      qc.invalidateQueries({ queryKey: ['social', 'connectors'] })
    },
  })
}

export function useImportSocialPost(investigationId: string, runId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ postId, role }: { postId: string; role: string }) => api.importSocialPost(investigationId, runId, postId, role),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'social-run', runId] })
      qc.invalidateQueries({ queryKey: qk.documents(investigationId) })
      qc.invalidateQueries({ queryKey: qk.investigations })
    },
  })
}

// ------------------------------------------------------------------ F07 audience reactions
const reactionBusy = (s: string) => busy(s as never) || s === 'waiting'

export const useReactionModels = () =>
  useQuery({ queryKey: ['reactions', 'models'], queryFn: api.reactionModels, staleTime: 60_000, retry: false })

export const useReactionTargets = (investigationId: string) =>
  useQuery({ queryKey: ['investigations', investigationId, 'reaction-targets'], queryFn: () => api.listReactionTargets(investigationId) })

export const useReactionAnalyses = (investigationId: string) =>
  useQuery({
    queryKey: ['investigations', investigationId, 'reaction-analyses'],
    queryFn: () => api.listReactionAnalyses(investigationId),
    refetchInterval: (q) => (q.state.data?.some((r) => reactionBusy(r.state)) ? 2000 : false),
  })

export const useReactionAnalysis = (investigationId: string, analysisId: string | undefined) =>
  useQuery({
    queryKey: ['investigations', investigationId, 'reaction-analyses', analysisId ?? ''],
    queryFn: () => api.getReactionAnalysis(investigationId, analysisId!),
    enabled: !!analysisId,
    refetchInterval: (q) => (q.state.data && reactionBusy(q.state.data.state) ? 1500 : false),
  })

function useInvalidateReactions(investigationId: string) {
  const qc = useQueryClient()
  return () => {
    qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'reaction-analyses'] })
    qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'reaction-targets'] })
    qc.invalidateQueries({ queryKey: ['investigations', investigationId, 'social'] })
    qc.invalidateQueries({ queryKey: ['social', 'connectors'] })
  }
}

export function useStartReactionCollection(investigationId: string) {
  const invalidate = useInvalidateReactions(investigationId)
  return useMutation({
    mutationFn: (body: Parameters<typeof api.startReactionCollection>[1]) => api.startReactionCollection(investigationId, body),
    onSettled: invalidate,
  })
}

export function useReanalyseReactions(investigationId: string) {
  const invalidate = useInvalidateReactions(investigationId)
  return useMutation({
    mutationFn: ({ targetId, collectionRunId }: { targetId: string; collectionRunId: string }) =>
      api.reanalyseReactions(investigationId, targetId, collectionRunId),
    onSettled: invalidate,
  })
}

export function useCancelReactionAnalysis(investigationId: string) {
  const invalidate = useInvalidateReactions(investigationId)
  return useMutation({ mutationFn: (analysisId: string) => api.cancelReactionAnalysis(investigationId, analysisId), onSettled: invalidate })
}

export function useDeleteReactionCollection(investigationId: string) {
  const invalidate = useInvalidateReactions(investigationId)
  return useMutation({ mutationFn: (runId: string) => api.deleteSocialSearch(investigationId, runId), onSettled: invalidate })
}

export function useReviewReaction(investigationId: string, analysisId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ postId, field, label, note }: { postId: string; field: 'sentiment' | 'stance'; label: string | null; note: string }) =>
      api.reviewReaction(investigationId, analysisId, postId, field, label, note),
    onSuccess: (r) => qc.setQueryData(['investigations', investigationId, 'reaction-analyses', analysisId], r),
  })
}
