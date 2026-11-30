import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './client'
import type { ContextSlots, SearchFilters, SubmitInput } from './types'

export const qk = {
  investigations: ['investigations'] as const,
  investigation: (id: string) => ['investigations', id] as const,
  jobs: (id: string) => ['investigations', id, 'jobs'] as const,
  documents: (id: string) => ['investigations', id, 'documents'] as const,
  passages: (versionId: string) => ['passages', versionId] as const,
  attached: (id: string) => ['investigations', id, 'attached'] as const,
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
