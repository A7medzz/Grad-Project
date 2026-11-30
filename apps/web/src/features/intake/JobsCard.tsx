import { useTranslation } from 'react-i18next'
import { useJobAction, useJobs } from '../../api/hooks'
import type { Job } from '../../api/types'
import { Badge, Button, Card, type Tone } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'

function status(job: Job): { tone: Tone; key: string } {
  if (job.state === 'running' || job.state === 'queued') return { tone: 'primary', key: `jobs.state.${job.state}` }
  if (job.state === 'cancelled') return { tone: 'neutral', key: 'jobs.state.cancelled' }
  if (job.outcome === 'unsupported') return { tone: 'warning', key: 'jobs.outcome.unsupported' }
  if (job.outcome === 'partial') return { tone: 'warning', key: 'jobs.outcome.partial' }
  if (job.outcome === 'rejected') return { tone: 'danger', key: 'jobs.outcome.rejected' }
  if (job.state === 'failed') return { tone: 'danger', key: 'jobs.state.failed' }
  return { tone: 'success', key: 'jobs.state.succeeded' }
}

export function JobsCard({ investigationId, onOpenDocument }: { investigationId: string; onOpenDocument: (versionId: string) => void }) {
  const { t } = useTranslation()
  const { data: jobs, isLoading } = useJobs(investigationId)
  const action = useJobAction(investigationId)

  return (
    <Card className="flex flex-col p-5">
      <div className="flex items-center gap-2 pb-1">
        <h2 className="text-sm font-semibold">{t('jobs.title')}</h2>
        {jobs && <Badge className="ms-auto">{jobs.length}</Badge>}
      </div>
      {isLoading && <p className="py-3 text-xs text-ink-muted">{t('common.loading')}</p>}
      {jobs?.length === 0 && <p className="py-3 text-xs text-ink-muted">{t('jobs.empty')}</p>}
      <ul aria-live="polite" className="divide-y divide-line">
        {jobs?.map((job) => {
          const s = status(job)
          const running = job.state === 'running' || job.state === 'queued'
          return (
            <li key={job.id} className="flex items-center gap-3 py-3">
              <span className="grid size-8.5 shrink-0 place-items-center rounded-sm bg-surface-muted text-ink-muted">
                <Icon name={job.inputKind === 'pdf' ? 'file' : job.inputKind === 'url' ? 'link' : 'text'} />
              </span>
              <div className="min-w-0 flex-1">
                {job.documentId ? (
                  <button type="button" onClick={() => onOpenDocument(job.documentId!)} className="block max-w-full truncate text-start text-[13px] font-medium hover:text-primary hover:underline" dir="auto">
                    {job.label}
                  </button>
                ) : (
                  <p className="truncate text-[13px] font-medium" dir="auto">{job.label}</p>
                )}
                <p className={`text-xs ${s.tone === 'danger' ? 'text-danger' : 'text-ink-muted'}`}>{job.messageKey ? t(job.messageKey) : ''}</p>
                {running && (
                  <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-valuenow={job.progress} aria-valuemin={0} aria-valuemax={100}>
                    <div className="h-full bg-primary transition-[width] duration-500" style={{ width: `${job.progress}%` }} />
                  </div>
                )}
              </div>
              <div className="flex shrink-0 flex-col items-end gap-1">
                <Badge tone={s.tone}>{running ? t('jobs.running', { progress: job.progress }) : t(s.key)}</Badge>
                {running && <Button variant="ghost" className="px-2 py-1" onClick={() => action.mutate({ jobId: job.id, action: 'cancel' })}>{t('jobs.cancel')}</Button>}
                {(job.state === 'cancelled' || job.outcome === 'source_error') && (
                  <Button variant="ghost" className="px-2 py-1" onClick={() => action.mutate({ jobId: job.id, action: 'retry' })}>{t('jobs.retry')}</Button>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}
