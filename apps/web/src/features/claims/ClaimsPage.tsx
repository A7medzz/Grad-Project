// F03 — grounded summaries and editable claims; F04 per claim (saved previous-check runs, stale after edits).
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError, usingMock } from '../../api/client'
import {
  useCancelSummaryRun, useClaimRevisions, useClaims, useCreateClaim, useDocuments, useGenerator, usePassages,
  usePriorCheckRuns, useRunPriorChecks, useStartSummaryRun, useSummaryRuns, useUpdateClaim,
} from '../../api/hooks'
import type { Claim, ClaimKind, ClaimStatus, SummaryRun } from '../../api/types'
import { Badge, Button, Card, Segmented, Spinner } from '../../components/ui'
import type { Tone } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'
import { formatDateTime } from '../../lib/format'
import { PriorMatchList } from '../factchecks/PriorMatches'

type Filter = 'all' | ClaimStatus
const STATUS_TONE: Record<ClaimStatus, Tone> = { proposed: 'ai', selected: 'success', rejected: 'neutral' }
const OUTCOME_TONE = { same_claim_found: 'success', related_only: 'warning', no_match: 'neutral' } as const

export function ClaimsPage() {
  const { investigationId = '' } = useParams()
  const { t } = useTranslation()
  const { data: claims = [], isLoading } = useClaims(investigationId)
  const [filter, setFilter] = useState<Filter>('all')
  const shown = claims.filter((c) => filter === 'all' || c.status === filter)
  const count = (s: ClaimStatus) => claims.filter((c) => c.status === s).length

  return (
    <div className="flex gap-6">
      <div className="flex w-105 shrink-0 flex-col gap-4">
        {usingMock && <p className="rounded-md bg-warning-soft p-3 text-xs text-warning">{t('claims.needsBackend')}</p>}
        <SummaryCard investigationId={investigationId} />
        <DirectClaimCard investigationId={investigationId} />
        <div className="flex gap-2.5 rounded-md bg-primary-soft p-3.5 text-xs leading-relaxed text-primary">
          <Icon name="info" className="mt-0.5" />
          <p>{t('claims.notice')}</p>
        </div>
      </div>

      <section className="flex min-w-0 flex-1 flex-col gap-3.5" aria-live="polite">
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 className="text-base font-semibold">{t('claims.title')}</h2>
          <span className="text-[13px] text-ink-muted">{t('claims.count', { count: claims.length })}</span>
          <span className="ms-auto">
            <Segmented<Filter>
              label={t('claims.filterLabel')}
              value={filter}
              onChange={setFilter}
              options={[
                { value: 'all', label: t('claims.filter.all') },
                { value: 'proposed', label: `${t('claims.status.proposed')} · ${count('proposed')}` },
                { value: 'selected', label: `${t('claims.status.selected')} · ${count('selected')}` },
                { value: 'rejected', label: `${t('claims.status.rejected')} · ${count('rejected')}` },
              ]}
            />
          </span>
        </div>
        {isLoading && <p className="text-sm text-ink-muted">{t('common.loading')}</p>}
        {!isLoading && claims.length === 0 && (
          <Card className="border-dashed p-6">
            <p className="text-[13px] font-medium">{t('claims.empty')}</p>
            <p className="mt-1 text-xs text-ink-muted">{t('claims.emptyHint')}</p>
          </Card>
        )}
        {shown.map((c) => <ClaimCard key={c.id} claim={c} investigationId={investigationId} />)}
      </section>
    </div>
  )
}

// ------------------------------------------------------------------ summary / extraction
function SummaryCard({ investigationId }: { investigationId: string }) {
  const { t, i18n } = useTranslation()
  const lng = i18n.resolvedLanguage ?? 'en'
  const [params, setParams] = useSearchParams()
  const { data: docs = [] } = useDocuments(investigationId)
  const versionId = docs.find((d) => d.id === params.get('doc'))?.id ?? docs[0]?.id
  const gen = useGenerator()
  const { data: runs = [] } = useSummaryRuns(investigationId, versionId)
  const start = useStartSummaryRun(investigationId)
  const cancel = useCancelSummaryRun(investigationId)
  const run = runs[0]
  const busy = run && (run.state === 'queued' || run.state === 'running')

  if (!docs.length) {
    return (
      <Card className="p-5">
        <h2 className="text-sm font-semibold">{t('claims.summary.title')}</h2>
        <p className="mt-2 text-xs text-ink-muted">{t('claims.summary.noDocs')}</p>
      </Card>
    )
  }

  return (
    <Card className="flex flex-col gap-3 p-5">
      <div className="flex items-center gap-2">
        <h2 className="text-sm font-semibold">{t('claims.summary.title')}</h2>
        <span className="ms-auto">
          {/* Claim neither state until the status is known: the run itself records which method was used. */}
          {gen.data?.available
            ? <Badge tone="ai"><Icon name="sparkle" size={12} />{t('claims.gen.local', { model: gen.data.model })}</Badge>
            : gen.data
              ? <Badge tone="warning">{t('claims.gen.baseline')}</Badge>
              : gen.isError ? <Badge>{t('claims.gen.unknown')}</Badge> : <Spinner />}
        </span>
      </div>
      {!gen.data?.available && gen.data && <p className="text-[11px] text-ink-muted">{t(`claims.gen.reason.${gen.data.reason}`, { model: gen.data.model, defaultValue: gen.data.reason })}</p>}
      <select
        aria-label={t('claims.summary.document')}
        value={versionId}
        onChange={(e) => setParams((p) => { p.set('doc', e.target.value); return p }, { replace: true })}
        className="rounded-sm border border-line bg-surface px-2 py-1.5 text-[13px]"
      >
        {docs.map((d) => <option key={d.id} value={d.id}>{d.fileName ?? d.title}</option>)}
      </select>
      <div className="flex gap-2">
        {busy && run ? (
          <Button variant="secondary" onClick={() => cancel.mutate(run.id)}>{t('jobs.cancel')}</Button>
        ) : null}
        <Button className="ms-auto" disabled={!versionId || busy || start.isPending || usingMock} onClick={() => versionId && start.mutate(versionId)}>
          {(busy || start.isPending) && <Spinner />}
          {run ? t('claims.summary.rerun') : t('claims.summary.run')}
        </Button>
      </div>
      {start.error instanceof ApiError && <p role="alert" className="text-xs text-danger">{t('common.error')}</p>}
      {run && <RunView run={run} investigationId={investigationId} lng={lng} />}
      {runs.length > 1 && <p className="text-[11px] text-ink-muted">{t('claims.summary.earlier', { count: runs.length - 1 })}</p>}
    </Card>
  )
}

function RunView({ run, investigationId, lng }: { run: SummaryRun; investigationId: string; lng: string }) {
  const { t } = useTranslation()
  const { data: passages = [] } = usePassages(run.versionId, investigationId)
  const byId = useMemo(() => new Map(passages.map((p) => [p.id, p])), [passages])
  const s = run.stats
  const busy = run.state === 'queued' || run.state === 'running'
  return (
    <div className="flex flex-col gap-2.5 border-t border-line pt-3">
      <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-ink-muted">
        <Badge tone={run.state === 'failed' ? 'danger' : run.outcome === 'partial' ? 'warning' : busy ? 'primary' : 'success'}>
          {t(run.messageKey ?? 'claims.msg.queued')}
        </Badge>
        <Badge tone="ai">{run.method === 'llm' ? run.model : t(`claims.method.${run.method}`)}</Badge>
        <span className="ms-auto">{formatDateTime(run.createdAt, lng)}</span>
      </div>
      {busy && (
        <div className="h-1.5 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-valuenow={run.progress} aria-valuemin={0} aria-valuemax={100}>
          <div className="h-full bg-primary transition-all" style={{ width: `${run.progress}%` }} />
        </div>
      )}
      {run.state === 'succeeded' && (
        <>
          <p className="text-[11px] text-ink-muted">
            {t('claims.summary.stats', {
              proposed: s.claimsProposed ?? 0, duplicate: s.claimsDuplicate ?? 0, dropped: s.claimsDropped ?? 0,
              chunks: s.chunks ?? 0, total: s.chunksTotal ?? 0, seconds: Math.round((s.latencyMs ?? 0) / 1000),
            })}
          </p>
          {run.outcome === 'partial' && (s.chunksTotal ?? 0) > (s.chunks ?? 0) && (
            <p className="text-[11px] text-warning">{t('claims.summary.truncated', { covered: s.charsCovered, total: s.charsTotal })}</p>
          )}
          {(s.fallbackChunks ?? 0) > 0 && <p className="text-[11px] text-warning">{t('claims.summary.fallback', { count: s.fallbackChunks })}</p>}
          <h3 className="text-[11px] font-medium tracking-wide text-ink-muted uppercase">{t('claims.summary.heading')}</h3>
          {run.summary.length === 0 && <p className="text-xs text-ink-muted">{t('claims.summary.none')}</p>}
          <ul className="flex flex-col gap-2">
            {run.summary.map((st, i) => (
              <li key={i} className="flex flex-col gap-1">
                <p className="source-text text-[13px] leading-relaxed" dir="auto">{st.text}</p>
                <div className="flex flex-wrap gap-1">
                  {st.citations.map((c) => (
                    <span key={c.passageId} title={byId.get(c.passageId)?.text} className="cursor-help rounded-sm bg-surface-muted px-1.5 py-0.5 font-mono text-[10px] text-ink-muted" dir="ltr">
                      {c.page ? `p.${c.page} ` : ''}¶{c.paragraph}
                    </span>
                  ))}
                  {st.numbersNotInSource.length > 0 && (
                    <Badge tone="danger">{t('claims.summary.unsupportedNumbers', { numbers: st.numbersNotInSource.join(', ') })}</Badge>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
      {run.state === 'failed' && <p className="text-xs text-danger">{t('claims.msg.failed')}</p>}
    </div>
  )
}

function DirectClaimCard({ investigationId }: { investigationId: string }) {
  const { t } = useTranslation()
  const [text, setText] = useState('')
  const create = useCreateClaim(investigationId)
  return (
    <Card className="flex flex-col gap-2.5 p-5">
      <label className="flex flex-col gap-2">
        <span className="text-sm font-semibold">{t('claims.direct.title')}</span>
        <textarea value={text} onChange={(e) => setText(e.target.value)} dir="auto" rows={2} maxLength={2000}
          placeholder={t('claims.direct.placeholder')}
          className="source-text resize-y rounded-sm border border-line p-2.5 text-sm focus:border-primary focus:outline-none" />
      </label>
      {create.isError && <p role="alert" className="text-xs text-danger">{t('common.error')}</p>}
      <Button className="self-end" disabled={!text.trim() || create.isPending || usingMock}
        onClick={() => create.mutate({ text }, { onSuccess: () => setText('') })}>
        <Icon name="plus" size={14} />{t('claims.direct.add')}
      </Button>
    </Card>
  )
}

// ------------------------------------------------------------------ one claim
function ClaimCard({ claim, investigationId }: { claim: Claim; investigationId: string }) {
  const { t, i18n } = useTranslation()
  const lng = i18n.resolvedLanguage ?? 'en'
  const update = useUpdateClaim(investigationId, claim.id)
  const prior = useRunPriorChecks(investigationId, claim.id)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(claim.text)
  const [kind, setKind] = useState<ClaimKind>(claim.kind)
  const [note, setNote] = useState('')
  const [panel, setPanel] = useState<'none' | 'history' | 'prior'>('none')
  const conflict = update.error instanceof ApiError && update.error.code === 'revision_conflict'
  const g = claim.grounding
  const pc = claim.priorChecks

  const save = () => update.mutate(
    { revision: claim.revision, text: draft !== claim.text ? draft : undefined, kind: kind !== claim.kind ? kind : undefined, note: note || undefined },
    { onSuccess: () => { setEditing(false); setNote('') } },
  )
  const setStatus = (status: ClaimStatus) => update.mutate({ revision: claim.revision, status })

  return (
    <Card className={`flex flex-col gap-3 p-4.5 ${claim.status === 'rejected' ? 'opacity-70' : ''}`}>
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge tone={STATUS_TONE[claim.status]}>{t(`claims.status.${claim.status}`)}</Badge>
        <Badge tone={claim.origin === 'direct' ? 'human' : 'ai'}>{t(`claims.origin.${claim.origin}`)}</Badge>
        <Badge tone={claim.kind === 'factual' ? 'primary' : 'warning'}>{t(`claims.kind.${claim.kind}`)}</Badge>
        <span className="ms-auto font-mono text-[11px] text-ink-muted" dir="ltr">rev {claim.revision} · {t(`claims.author.${claim.lastAuthor}`)}</span>
      </div>

      {editing ? (
        <div className="flex flex-col gap-2">
          <textarea value={draft} onChange={(e) => setDraft(e.target.value)} dir="auto" rows={3} maxLength={2000} aria-label={t('claims.edit.text')}
            className="source-text resize-y rounded-sm border border-primary p-2.5 text-[15px] focus:outline-none" />
          <div className="flex flex-wrap items-center gap-2">
            <select value={kind} onChange={(e) => setKind(e.target.value as ClaimKind)} aria-label={t('claims.edit.kind')}
              className="rounded-sm border border-line bg-surface px-2 py-1 text-xs">
              {(['factual', 'opinion', 'unverifiable'] as const).map((k) => <option key={k} value={k}>{t(`claims.kind.${k}`)}</option>)}
            </select>
            <input value={note} onChange={(e) => setNote(e.target.value)} placeholder={t('claims.edit.note')} dir="auto" maxLength={2000}
              className="min-w-40 flex-1 rounded-sm border border-line px-2 py-1 text-xs focus:border-primary focus:outline-none" />
          </div>
          {conflict && <p role="alert" className="text-xs text-danger">{t('claims.edit.conflict')}</p>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => { setEditing(false); setDraft(claim.text); setKind(claim.kind); update.reset() }}>{t('claims.edit.cancel')}</Button>
            <Button disabled={!draft.trim() || update.isPending || (draft === claim.text && kind === claim.kind && !note)} onClick={save}>
              {update.isPending && <Spinner />}{t('claims.edit.save')}
            </Button>
          </div>
        </div>
      ) : (
        <p className="source-text text-[16px] font-medium leading-relaxed" dir="auto">{claim.text}</p>
      )}

      {claim.source && (
        <div className="flex flex-col gap-1.5 rounded-sm border-s-2 border-ai bg-surface-muted p-2.5">
          <p className="flex items-center gap-1.5 text-[11px] text-ink-muted">
            <Icon name="quote" size={12} />
            <bdi>{claim.source.documentTitle ?? t('viewer.unknown')}</bdi>
            <span dir="ltr" className="font-mono">{claim.source.page ? `· p.${claim.source.page}` : ''} · {claim.source.charStart}–{claim.source.charEnd}</span>
          </p>
          <p className="source-text text-[13px]" dir="auto">{claim.source.quote}</p>
          <div className="flex flex-wrap gap-1">
            {g.quoteMatch && g.quoteMatch !== 'exact' && <Badge tone="warning">{t(`claims.grounding.${g.quoteMatch}`)}</Badge>}
            {g.rewriteRejected && <Badge tone="warning">{t('claims.grounding.rewriteRejected')}</Badge>}
            {!!g.addedTerms?.length && claim.lastAuthor === 'ai' && (
              <Badge tone="danger"><bdi>{t('claims.grounding.added', { words: g.addedTerms.join('، ') })}</bdi></Badge>
            )}
          </div>
        </div>
      )}

      <SlotLine claim={claim} />

      <div className="flex flex-wrap items-center gap-1.5">
        {claim.status !== 'selected' && <Button variant="secondary" disabled={update.isPending} onClick={() => setStatus('selected')}><Icon name="check" size={14} />{t('claims.action.select')}</Button>}
        {claim.status !== 'rejected' && <Button variant="secondary" disabled={update.isPending} onClick={() => setStatus('rejected')}><Icon name="x" size={14} />{t('claims.action.reject')}</Button>}
        {!editing && <Button variant="ghost" onClick={() => { setDraft(claim.text); setKind(claim.kind); setEditing(true) }}><Icon name="notes" size={14} />{t('claims.action.edit')}</Button>}
        <Button variant="ghost" aria-expanded={panel === 'history'} onClick={() => setPanel((p) => (p === 'history' ? 'none' : 'history'))}>
          <Icon name="history" size={14} />{t('claims.action.history')}
        </Button>
        <Button className="ms-auto" disabled={prior.isPending} onClick={() => prior.mutate(claim.revision, { onSuccess: () => setPanel('prior') })}>
          {prior.isPending ? <Spinner /> : <Icon name="search" size={14} />}{t('claims.action.prior')}
        </Button>
        <Link to={`../assessment?claim=${claim.id}`} className="inline-flex items-center gap-1.5 rounded-sm border border-line px-3.5 py-2 text-[13px] font-medium hover:bg-surface-muted">
          <Icon name="sparkle" size={14} />{t('claims.action.assess')}
        </Link>
      </div>
      {!editing && conflict && <p role="alert" className="text-xs text-danger">{t('claims.edit.conflict')}</p>}

      {pc && (
        <button type="button" onClick={() => setPanel((p) => (p === 'prior' ? 'none' : 'prior'))} aria-expanded={panel === 'prior'}
          className="flex flex-wrap items-center gap-2 rounded-sm border border-line px-3 py-2 text-start text-xs hover:bg-surface-muted">
          <Badge tone={OUTCOME_TONE[pc.outcome]}>{t(`claims.prior.outcome.${pc.outcome}`, { count: pc.count })}</Badge>
          {pc.stale && <Badge tone="warning">{t('claims.prior.stale', { rev: pc.claimRevision })}</Badge>}
          <span className="ms-auto text-ink-muted">{formatDateTime(pc.createdAt, lng)} · {panel === 'prior' ? t('claims.prior.hide') : t('claims.prior.show')}</span>
        </button>
      )}
      {panel === 'history' && <History investigationId={investigationId} claimId={claim.id} lng={lng} />}
      {panel === 'prior' && <PriorResults investigationId={investigationId} claimId={claim.id} lng={lng} />}
    </Card>
  )
}

function SlotLine({ claim }: { claim: Claim }) {
  const { t } = useTranslation()
  const s = claim.slots
  const items: Array<[string, string]> = []
  if (s.date) items.push([t('prior.slot.date'), s.date])
  if (s.quantity) items.push([t('prior.slot.quantity'), s.quantity])
  const ents = s.entities?.length ? s.entities : s.entity ? [s.entity] : []
  if (ents.length) items.push([t('prior.slot.entity'), ents.join(', ')])
  if (s.negation) items.push([t('prior.slot.negation'), t('prior.yes')])
  if (s.modality !== 'asserted') items.push([t('prior.slot.modality'), t(`prior.modality.${s.modality}`)])
  if (!items.length) return null
  return (
    <div className="flex flex-wrap gap-1.5 text-[11px]">
      {items.map(([k, v]) => <span key={k} className="rounded-full bg-surface-muted px-2 py-0.5 text-ink-muted">{k}: <bdi className="text-ink">{v}</bdi></span>)}
    </div>
  )
}

function History({ investigationId, claimId, lng }: { investigationId: string; claimId: string; lng: string }) {
  const { t } = useTranslation()
  const { data = [], isLoading } = useClaimRevisions(investigationId, claimId, true)
  if (isLoading) return <p className="text-xs text-ink-muted">{t('common.loading')}</p>
  return (
    <ol className="flex flex-col divide-y divide-line rounded-sm border border-line" aria-label={t('claims.action.history')}>
      {data.map((r, i) => {
        const prev = data[i + 1]
        return (
          <li key={r.revision} className="flex flex-col gap-1 p-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-1.5 text-ink-muted">
              <span className="font-mono" dir="ltr">rev {r.revision}</span>
              <Badge tone={r.author === 'ai' ? 'ai' : 'human'}>{t(`claims.author.${r.author}`)}</Badge>
              <span>{r.change.split(',').map((c) => t(`claims.change.${c.split(':')[0]}`, { value: c.split(':')[1] ? t(`claims.${c.startsWith('kind') ? 'kind' : 'status'}.${c.split(':')[1]}`) : '' })).join(' · ')}</span>
              <span className="ms-auto">{formatDateTime(r.createdAt, lng)}</span>
            </div>
            {(!prev || prev.text !== r.text) && <p className="source-text text-[13px]" dir="auto">{r.text}</p>}
            {r.note && <p className="italic text-ink-muted" dir="auto">“{r.note}”</p>}
          </li>
        )
      })}
    </ol>
  )
}

function PriorResults({ investigationId, claimId, lng }: { investigationId: string; claimId: string; lng: string }) {
  const { t } = useTranslation()
  const { data = [], isLoading } = usePriorCheckRuns(investigationId, claimId, true)
  if (isLoading) return <p className="text-xs text-ink-muted">{t('common.loading')}</p>
  const run = data[0]
  if (!run) return <p className="text-xs text-ink-muted">{t('claims.prior.none')}</p>
  return (
    <div className="flex flex-col gap-2.5">
      {run.stale && <p className="rounded-sm bg-warning-soft p-2.5 text-xs text-warning">{t('claims.prior.staleHint', { rev: run.claimRevision })}</p>}
      <PriorMatchList key={run.id} matches={run.matches} lng={lng} />
      {data.length > 1 && <p className="text-[11px] text-ink-muted">{t('claims.prior.earlier', { count: data.length - 1 })}</p>}
    </div>
  )
}
