// F05 — evidence-assisted claim assessment. The provisional label is an AI suggestion produced by a written
// rule over the evidence table; the human conclusion is a separate record below it.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams, useSearchParams } from 'react-router-dom'
import { ApiError, usingMock } from '../../api/client'
import {
  useAddConclusion, useAssessments, useCancelAssessment, useClaims, useConclusions, useDecideEvidence, useGenerator, useResumeAssessment,
  useStartAssessment,
} from '../../api/hooks'
import type { AssessmentLabel, AssessmentRun, Claim, EvidenceItem, EvidenceRelation, HumanLabel } from '../../api/types'
import { Badge, Button, Card, Spinner, type Tone } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'
import { dirFor, formatDate, formatDateTime } from '../../lib/format'
import { plainValue } from '../factchecks/relations'

const LABEL_TONE: Record<HumanLabel, Tone> = { supported: 'success', refuted: 'danger', conflicting: 'warning', insufficient: 'neutral', unresolved: 'neutral' }
const REL_TONE: Record<EvidenceRelation, Tone> = { supports: 'success', contradicts: 'danger', not_established: 'primary', not_relevant: 'neutral' }
const REL_ORDER: EvidenceRelation[] = ['contradicts', 'supports', 'not_established', 'not_relevant']
const HUMAN: HumanLabel[] = ['supported', 'refuted', 'conflicting', 'insufficient', 'unresolved']

export function AssessmentPage() {
  const { t } = useTranslation()
  const { investigationId = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const { data: claims = [], isLoading } = useClaims(investigationId)
  const usable = claims.filter((c) => c.status !== 'rejected')
  const claim = usable.find((c) => c.id === params.get('claim')) ?? usable[0]

  return (
    <div className="flex gap-6">
      <aside className="flex w-80 shrink-0 flex-col gap-2" aria-label={t('assess.claims')}>
        <h2 className="text-sm font-semibold">{t('assess.claims')}</h2>
        {usingMock && <p className="rounded-md bg-warning-soft p-3 text-xs text-warning">{t('claims.needsBackend')}</p>}
        {isLoading && <p className="text-xs text-ink-muted">{t('common.loading')}</p>}
        {!isLoading && !usable.length && <p className="rounded-md border border-dashed border-line p-3 text-xs text-ink-muted">{t('assess.noClaims')}</p>}
        {usable.map((c) => (
          <button key={c.id} type="button" onClick={() => setParams({ claim: c.id }, { replace: true })} aria-current={c.id === claim?.id}
            className={`rounded-md border p-3 text-start text-[13px] ${c.id === claim?.id ? 'border-primary bg-primary-soft' : 'border-line bg-surface hover:border-primary/40'}`}>
            <span className="source-text line-clamp-3" dir="auto">{c.text}</span>
            <span className="mt-1.5 flex flex-wrap gap-1">
              <Badge tone={c.status === 'selected' ? 'success' : 'ai'}>{t(`claims.status.${c.status}`)}</Badge>
              {c.kind !== 'factual' && <Badge tone="warning">{t(`claims.kind.${c.kind}`)}</Badge>}
            </span>
          </button>
        ))}
      </aside>
      <section className="flex min-w-0 flex-1 flex-col gap-4" aria-live="polite">
        {claim ? <ClaimAssessment key={claim.id} claim={claim} investigationId={investigationId} /> : null}
      </section>
    </div>
  )
}

function ClaimAssessment({ claim, investigationId }: { claim: Claim; investigationId: string }) {
  const { t, i18n } = useTranslation()
  const lng = i18n.resolvedLanguage ?? 'en'
  const gen = useGenerator()
  const { data: runs = [] } = useAssessments(investigationId, claim.id)
  const start = useStartAssessment(investigationId, claim.id)
  const run = runs[0]
  const busy = run && (run.state === 'queued' || run.state === 'running')
  const [questions, setQuestions] = useState<string[] | null>(null)
  const [reviewFirst, setReviewFirst] = useState(false)
  const paused = run?.state === 'paused'
  const qs = questions ?? (run?.questions.filter((q) => q.aspect !== 'direct').map((q) => q.text) ?? [])
  const conflict = start.error instanceof ApiError && start.error.code === 'revision_conflict'

  return (
    <>
      <Card className="flex flex-col gap-3 p-5">
        <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
          <span className="font-medium tracking-wide uppercase">{t('assess.claimUnder')}</span>
          <span className="font-mono" dir="ltr">rev {claim.revision}</span>
          <span className="ms-auto">
            {gen.data?.available ? <Badge tone="ai"><Icon name="sparkle" size={12} />{t('claims.gen.local', { model: gen.data.model })}</Badge>
              : gen.data ? <Badge tone="warning">{t('assess.heuristicMode')}</Badge> : null}
          </span>
        </div>
        <p className="source-text text-[17px] font-semibold" dir="auto">{claim.text}</p>
        {claim.kind !== 'factual' && <p className="rounded-sm bg-warning-soft p-2 text-xs text-warning">{t('assess.notFactual')}</p>}
        {!paused && <details className="rounded-sm border border-line p-3 text-xs" open={qs.length > 0}>
          <summary className="cursor-pointer font-medium">{t('assess.questions')} <span className="text-ink-muted">· {t('assess.questionsHint')}</span></summary>
          <ol className="mt-2 flex flex-col gap-1.5">
            <li className="flex items-center gap-2 text-ink-muted"><Badge>{t('assess.direct')}</Badge><span dir="auto" className="truncate">{claim.text}</span></li>
            {qs.map((q, i) => (
              <li key={i} className="flex items-center gap-2">
                <input value={q} dir="auto" onChange={(e) => setQuestions(qs.map((x, j) => (j === i ? e.target.value : x)))}
                  aria-label={t('assess.questionN', { n: i + 1 })} className="flex-1 rounded-sm border border-line px-2 py-1 focus:border-primary focus:outline-none" />
                <button type="button" aria-label={t('common.remove')} onClick={() => setQuestions(qs.filter((_, j) => j !== i))} className="rounded p-1 text-ink-muted hover:bg-surface-muted"><Icon name="x" size={12} /></button>
              </li>
            ))}
          </ol>
          {qs.length < 3 && <Button variant="ghost" className="mt-1.5" onClick={() => setQuestions([...qs, ''])}><Icon name="plus" size={12} />{t('assess.addQuestion')}</Button>}
          <p className="mt-1 text-[11px] text-ink-muted">{t('assess.autoQuestions')}</p>
        </details>}
        <div className="flex flex-wrap items-center gap-2">
          {run && <span className="text-xs text-ink-muted">{t('assess.lastRun', { when: formatDateTime(run.createdAt, lng) })}</span>}
          <label className="ms-auto flex items-center gap-1.5 text-xs" title={t('assess.reviewFirstHint')}>
            <input type="checkbox" checked={reviewFirst} onChange={(e) => setReviewFirst(e.target.checked)} />{t('assess.reviewFirst')}
          </label>
          <Button disabled={busy || paused || start.isPending || usingMock}
            onClick={() => start.mutate({ revision: claim.revision, questions: qs.filter((q) => q.trim()), reviewQuestions: reviewFirst }, { onSuccess: () => setQuestions(null) })}>
            {busy || start.isPending ? <Spinner /> : <Icon name="search" size={14} />}{run ? t('assess.rerun') : t('assess.run')}
          </Button>
        </div>
        {conflict && <p role="alert" className="text-xs text-danger">{t('claims.edit.conflict')}</p>}
        {start.isError && !conflict && <p role="alert" className="text-xs text-danger">{t('common.error')}</p>}
      </Card>

      {busy && run && (
        <Card className="flex items-center gap-3 p-4 text-xs">
          <Spinner /><span>{t(run.messageKey ?? 'assess.msg.queued')}</span>
          <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-muted"><span className="block h-full bg-primary transition-all" style={{ width: `${run.progress}%` }} /></span>
        </Card>
      )}
      {paused && run && <PausedQuestions key={run.id} run={run} claim={claim} investigationId={investigationId} />}
      {run?.state === 'failed' && <p role="alert" className="rounded-md bg-danger-soft p-3 text-xs text-danger">{t(run.messageKey ?? 'assess.msg.error', { defaultValue: t('assess.msg.error') })}</p>}
      {run?.state === 'succeeded' && <RunResult run={run} claim={claim} investigationId={investigationId} lng={lng} />}
      <Conclusions claim={claim} run={run?.state === 'succeeded' ? run : undefined} investigationId={investigationId} lng={lng} />
    </>
  )
}

// Checkpoint: the run stopped after writing its questions and holds no worker. The user edits them, then the
// run continues against the same claim revision (the server refuses with 409 if the claim changed meanwhile).
function PausedQuestions({ run, claim, investigationId }: { run: AssessmentRun; claim: Claim; investigationId: string }) {
  const { t } = useTranslation()
  const resume = useResumeAssessment(investigationId, claim.id)
  const cancel = useCancelAssessment(investigationId, claim.id)
  const [qs, setQs] = useState(run.questions.filter((q) => q.aspect !== 'direct').map((q) => q.text))
  const err = resume.error instanceof ApiError ? resume.error.code : null
  return (
    <Card className="flex flex-col gap-3 border-primary p-5">
      <div className="flex items-center gap-2"><Badge tone="primary">{t('assess.pausedBadge')}</Badge><h3 className="text-sm font-semibold">{t('assess.pausedTitle')}</h3></div>
      <p className="text-xs text-ink-muted">{t('assess.pausedHint')}</p>
      <ol className="flex flex-col gap-1.5 text-xs">
        <li className="flex items-center gap-2 text-ink-muted"><Badge>{t('assess.direct')}</Badge><span dir="auto" className="truncate">{claim.text}</span></li>
        {qs.map((q, i) => (
          <li key={i} className="flex items-center gap-2">
            <input value={q} dir="auto" onChange={(e) => setQs(qs.map((x, j) => (j === i ? e.target.value : x)))} aria-label={t('assess.questionN', { n: i + 1 })}
              className="flex-1 rounded-sm border border-line px-2 py-1 focus:border-primary focus:outline-none" />
            <button type="button" aria-label={t('common.remove')} onClick={() => setQs(qs.filter((_, j) => j !== i))} className="rounded p-1 text-ink-muted hover:bg-surface-muted"><Icon name="x" size={12} /></button>
          </li>
        ))}
      </ol>
      {qs.length < 3 && <Button variant="ghost" className="self-start" onClick={() => setQs([...qs, ''])}><Icon name="plus" size={12} />{t('assess.addQuestion')}</Button>}
      {err && <p role="alert" className="text-xs text-danger">{err === 'revision_conflict' ? t('assess.pausedStale') : t('common.error')}</p>}
      <div className="flex items-center gap-2">
        <Button variant="ghost" disabled={cancel.isPending} onClick={() => cancel.mutate(run.id)}>{t('assess.pausedCancel')}</Button>
        <Button className="ms-auto" disabled={resume.isPending}
          onClick={() => resume.mutate({ runId: run.id, revision: claim.revision, questions: [claim.text, ...qs.filter((q) => q.trim())] })}>
          {resume.isPending ? <Spinner /> : <Icon name="search" size={14} />}{t('assess.pausedContinue')}
        </Button>
      </div>
    </Card>
  )
}

function RunResult({ run, claim, investigationId, lng }: { run: AssessmentRun; claim: Claim; investigationId: string; lng: string }) {
  const { t } = useTranslation()
  const decide = useDecideEvidence(investigationId, claim.id)
  const s = run.sufficiency
  const label = run.label as AssessmentLabel
  const counted = run.evidence.filter((e) => e.sourceRole !== 'previous_check')
  const factChecks = run.evidence.filter((e) => e.sourceRole === 'previous_check')
  const byRel = (r: EvidenceRelation) => counted.filter((e) => run.decisions[e.id] !== 'rejected' && (e.effective ?? e.modelRelation ?? e.relation) === r)
  const rejected = counted.filter((e) => run.decisions[e.id] === 'rejected')
  const refOf = (id: string) => run.evidence.find((e) => e.id === id)?.ref ?? '?'
  const [showIrrelevant, setShowIrrelevant] = useState(false)

  return (
    <>
      {run.stale && !run.missingVersions?.length && <p className="rounded-md bg-warning-soft p-3 text-xs text-warning">{t('assess.stale', { rev: run.claimRevision })}</p>}
      {!!run.missingVersions?.length && <p className="rounded-md bg-warning-soft p-3 text-xs text-warning">{t('assess.missingVersions', { count: run.missingVersions.length })}</p>}
      {!!Object.keys(run.inherited ?? {}).length && <p className="rounded-md bg-human-soft p-3 text-xs text-human">{t('assess.inheritedNote', { count: Object.keys(run.inherited ?? {}).length })}</p>}
      <Card className="flex flex-col gap-3 p-5">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="ai"><Icon name="sparkle" size={12} />{t('assess.aiSuggestion')}</Badge>
          <span className="text-xs text-ink-muted">{t(`assess.method.${run.method}`, { model: run.model })}</span>
        </div>
        <div className="flex flex-wrap items-baseline gap-3">
          <span className="text-xs text-ink-muted">{t('assess.provisional')}</span>
          <Badge tone={LABEL_TONE[label]} className="px-3 py-1 text-base">{t(`assess.label.${label}`)}</Badge>
        </div>
        <p className="text-[13px]">{t(`assess.labelExplain.${label}`)}</p>
        {run.explanation.length > 0 && (
          <ul className="flex flex-col gap-1.5 border-s-2 border-ai/40 ps-3">
            {run.explanation.map((st, i) => (
              <li key={i} className="text-[13px]" dir="auto">
                {st.text}{' '}
                {st.citations.map((c) => <a key={c} href={`#ev-${refOf(c)}`} className="me-1 rounded bg-ai-soft px-1 font-mono text-[10px] text-ai hover:underline">{refOf(c)}</a>)}
                {!!st.numbersNotInSource?.length && <Badge tone="danger" className="ms-1">{t('assess.numbersNotInSource', { n: st.numbersNotInSource.join(', ') })}</Badge>}
                {st.citesOnlyUnsettled && <Badge tone="warning" className="ms-1">{t('assess.citesOnlyUnsettled')}</Badge>}
              </li>
            ))}
          </ul>
        )}
        <details className="text-[11px] text-ink-muted"><summary className="cursor-pointer">{t('assess.howDecided')}</summary><p className="mt-1">{t('assess.rule')}</p></details>
      </Card>

      <Card className="flex flex-col gap-3 p-5">
        <h3 className="text-sm font-semibold">{t('assess.sufficiency')}</h3>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Tile tone="success" value={s.supportingGroups ?? 0} label={t('assess.tile.supporting')} sub={t('assess.tile.passages', { count: s.supporting ?? 0 })} />
          <Tile tone="danger" value={s.contradictingGroups ?? 0} label={t('assess.tile.contradicting')} sub={t('assess.tile.passages', { count: s.contradicting ?? 0 })} />
          <Tile tone="primary" value={s.unsettled ?? 0} label={t('assess.tile.unsettled')} />
          <Tile tone="neutral" value={s.sourceGroups ?? 0} label={t('assess.tile.sources')} sub={t('assess.tile.used', { count: s.evidenceUsed ?? 0 })} />
        </div>
        <div>
          <p className="mb-1 text-xs font-medium">{t('assess.questionCoverage')}</p>
          <ul className="flex flex-col gap-1 text-xs">
            {(s.questions ?? []).map((q) => {
              const status = q.status ?? (q.answered ? 'answered' : 'unanswered')
              return (
                <li key={q.question} className="flex items-start gap-2">
                  {status === 'answered' ? <Icon name="check" size={14} className="mt-px text-success" />
                    : status === 'addressed' ? <Icon name="info" size={14} className="mt-px text-warning" /> : <Icon name="x" size={14} className="mt-px text-danger" />}
                  <span dir="auto" className="flex-1">{run.questions[q.question]?.text}
                    {!!run.questions[q.question]?.variants?.length && <span className="ms-1 text-[10px] text-ink-muted">({t('assess.alsoSearched', { q: run.questions[q.question].variants!.map((v) => v.text).join(' · ') })})</span>}
                  </span>
                  <span className="text-ink-muted">{status === 'answered' ? q.evidence.map(refOf).join(' ')
                    : status === 'addressed' ? t('assess.addressed', { refs: (q.addressedBy ?? []).map(refOf).join(' ') }) : t('assess.unanswered')}</span>
                </li>
              )
            })}
          </ul>
        </div>
        {!!s.gaps?.length && (
          <div>
            <p className="mb-1 text-xs font-medium">{t('assess.gapsTitle')}</p>
            <ul className="flex flex-col gap-1">
              {s.gaps.map((g) => <li key={g} className="flex items-start gap-2 rounded-sm bg-warning-soft px-2.5 py-1.5 text-xs text-warning"><Icon name="info" size={13} className="mt-px" />{t(`assess.gap.${g}`)}</li>)}
            </ul>
          </div>
        )}
        {run.prior?.sameClaim.length ? (
          <p className="rounded-sm bg-surface-muted p-2.5 text-xs">
            {t('assess.priorContext')}{' '}
            {run.prior.sameClaim.map((p, i) => <span key={i}><bdi className="font-medium">{p.publisher}</bdi>: «<bdi>{p.verdict}</bdi>»{i < run.prior!.sameClaim.length - 1 ? ' · ' : ''}</span>)}
          </p>
        ) : null}
      </Card>

      <section className="flex flex-col gap-3" aria-label={t('assess.evidence')}>
        <h3 className="text-sm font-semibold">{t('assess.evidence')} <span className="font-normal text-ink-muted">· {t('assess.evidenceHint')}</span></h3>
        {run.evidence.length === 0 && <Card className="border-dashed p-4 text-xs text-ink-muted">{t('assess.noEvidence')}</Card>}
        {REL_ORDER.map((r) => {
          const items = byRel(r)
          if (!items.length) return null
          const collapsed = r === 'not_relevant' && !showIrrelevant
          return (
            <div key={r} className="flex flex-col gap-2">
              <p className="flex items-center gap-2 text-xs font-semibold"><Badge tone={REL_TONE[r]}>{items.length}</Badge>{t(`assess.relGroup.${r}`)}</p>
              {collapsed
                ? <button type="button" onClick={() => setShowIrrelevant(true)} className="self-start rounded-sm border border-dashed border-line px-3 py-1.5 text-xs text-ink-muted hover:text-ink">{t('assess.showIrrelevant', { count: items.length })}</button>
                : items.map((e) => <EvidenceCard key={e.id} e={e} run={run} lng={lng} onDecide={(d) => decide.mutate({ runId: run.id, evidenceId: e.id, decision: d })} busy={decide.isPending} />)}
            </div>
          )
        })}
        {factChecks.length > 0 && (
          <details className="rounded-md border border-line bg-surface p-3 text-xs">
            <summary className="cursor-pointer font-semibold">{t('assess.factCheckGroup', { count: factChecks.length })}</summary>
            <p className="mt-1 text-ink-muted">{t('assess.factCheckHint')}</p>
            <div className="mt-2 flex flex-col gap-2">
              {factChecks.map((e) => <EvidenceCard key={e.id} e={e} run={run} lng={lng} onDecide={(d) => decide.mutate({ runId: run.id, evidenceId: e.id, decision: d })} busy={decide.isPending} />)}
            </div>
          </details>
        )}
        {!!run.decisionLog?.length && (
          <details className="text-xs">
            <summary className="cursor-pointer text-ink-muted">{t('assess.decisionLog', { count: run.decisionLog.length })}</summary>
            <ol className="mt-1 flex flex-col gap-0.5">
              {run.decisionLog.map((d, i) => (
                <li key={i} className="text-ink-muted">
                  <span className="font-mono">{refOf(d.evidence)}</span> · {d.decision ? t(`assess.decisionName.${d.decision}`) : t('assess.undone')} · {d.source === 'user' ? t('assess.byUser') : t('assess.inheritedFrom')} · {formatDateTime(d.at, lng)}
                </li>
              ))}
            </ol>
          </details>
        )}
        {rejected.length > 0 && (
          <details className="text-xs">
            <summary className="cursor-pointer text-ink-muted">{t('assess.rejected', { count: rejected.length })}</summary>
            <div className="mt-2 flex flex-col gap-2">
              {rejected.map((e) => <EvidenceCard key={e.id} e={e} run={run} lng={lng} onDecide={(d) => decide.mutate({ runId: run.id, evidenceId: e.id, decision: d })} busy={decide.isPending} />)}
            </div>
          </details>
        )}
      </section>
    </>
  )
}

function Tile({ tone, value, label, sub }: { tone: Tone; value: number; label: string; sub?: string }) {
  const ink = { success: 'text-success', danger: 'text-danger', primary: 'text-primary', neutral: 'text-ink', warning: 'text-warning', ai: 'text-ai', human: 'text-human' }[tone]
  return (
    <div className="rounded-md border border-line p-3">
      <p className={`text-2xl font-semibold ${ink}`}>{value}</p>
      <p className="text-xs font-medium">{label}</p>
      {sub && <p className="text-[11px] text-ink-muted">{sub}</p>}
    </div>
  )
}

function EvidenceCard({ e, run, lng, onDecide, busy }: { e: EvidenceItem; run: AssessmentRun; lng: string; onDecide: (d: 'accepted' | 'rejected' | null) => void; busy: boolean }) {
  const { t } = useTranslation()
  const decision = run.decisions[e.id]
  const eff = e.effective ?? e.modelRelation ?? e.relation
  const hl = e.modelQuote ?? e.sentence
  // Detail differences explain a contradiction; on other items they would only confuse.
  const diffs = eff === 'contradicts' ? e.comparison.filter((c) => c.status === 'differs') : []
  return (
    <Card id={`ev-${e.ref}`} className={`flex flex-col gap-2 p-4 ${decision === 'rejected' ? 'opacity-60' : ''}`}>
      <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
        <span className="rounded bg-ai-soft px-1.5 font-mono text-[11px] text-ai">{e.ref}</span>
        <Badge tone={REL_TONE[eff]}>{t(`assess.rel.${eff}`)}</Badge>
        {e.modelRelation && e.modelRelation !== e.relation && <Badge tone="neutral">{t('assess.heuristicSaid', { rel: t(`assess.rel.${e.relation}`) })}</Badge>}
        {e.disagreement && <Badge tone="warning">{t('assess.disagree')}</Badge>}
        {e.origin === 'attached' && <Badge tone="human">{t('assess.attached')}</Badge>}
        {e.dupGroup && <Badge tone="warning">{t('assess.copied')}</Badge>}
        {decision === 'accepted' && <Badge tone="human">{t('assess.accepted')}</Badge>}
        {run.inherited?.[e.id] && <Badge tone="human">{t('assess.inherited')}</Badge>}
        <span className="ms-auto"><bdi className="font-medium text-ink">{e.outlet}</bdi> · {e.publishedAt ? formatDate(e.publishedAt, lng) : t('search.dateUnknown')}{e.dataset ? ` · ${e.dataset}` : ''}</span>
      </div>
      <p className="text-xs font-medium" dir="auto">{e.title}</p>
      <p className="source-text text-[13px] leading-relaxed" dir={dirFor(e.language)}>
        {e.text.slice(0, hl.start)}<mark className="rounded bg-warning-soft px-0.5 text-ink">{e.text.slice(hl.start, hl.end)}</mark>{e.text.slice(hl.end)}
      </p>
      <p className="text-xs text-ink-muted">
        {e.modelReason && e.modelReason !== 'quote_not_found' ? <span dir="auto">{e.modelReason}</span> : t(`assess.reason.${e.reason.split(':')[0]}`, { slots: e.reason.split(':')[1]?.split(',').map((s) => t(`pm.slot.${s}`)).join(lng === 'ar' ? '، ' : ', ') })}
        {e.similarity != null && <span className="ms-2 font-mono text-[10px]" dir="ltr">sim {e.similarity.toFixed(2)}</span>}
      </p>
      {diffs.length > 0 && (
        <ul className="flex flex-wrap gap-1.5 text-[11px]">
          {diffs.map((c) => <li key={c.slot} className="rounded-full bg-danger-soft px-2 py-0.5 text-danger">{t('pm.diffItem', { slot: t(`pm.slot.${c.slot}`), ours: plainValue(c.slot, c.ours, t), theirs: plainValue(c.slot, c.theirs, t) })}</li>)}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-1.5">
        {decision !== 'accepted' && <Button variant="secondary" disabled={busy} onClick={() => onDecide('accepted')}><Icon name="check" size={13} />{t('assess.accept')}</Button>}
        {decision !== 'rejected' && <Button variant="secondary" disabled={busy} onClick={() => onDecide('rejected')}><Icon name="x" size={13} />{t('assess.reject')}</Button>}
        {decision && <Button variant="ghost" disabled={busy} onClick={() => onDecide(null)}>{t('assess.undo')}</Button>}
        {e.url && <a href={e.url} target="_blank" rel="noreferrer noopener" className="ms-auto text-xs font-medium text-primary hover:underline">{t('assess.openSource')} ↗</a>}
      </div>
    </Card>
  )
}

function Conclusions({ claim, run, investigationId, lng }: { claim: Claim; run?: AssessmentRun; investigationId: string; lng: string }) {
  const { t } = useTranslation()
  const { data = [] } = useConclusions(investigationId, claim.id)
  const add = useAddConclusion(investigationId, claim.id)
  const [label, setLabel] = useState<HumanLabel | ''>('')
  const [rationale, setRationale] = useState('')
  const [reviewer, setReviewer] = useState(() => localStorage.getItem('reviewerName') ?? '')
  return (
    <Card className="flex flex-col gap-3 p-5">
      <div className="flex items-center gap-2">
        <Badge tone="human">{t('assess.human')}</Badge>
        <h3 className="text-sm font-semibold">{t('assess.conclusionTitle')}</h3>
      </div>
      <p className="text-xs text-ink-muted">{t('assess.conclusionHint')}</p>
      <div role="radiogroup" aria-label={t('assess.conclusionTitle')} className="flex flex-wrap gap-1.5">
        {HUMAN.map((l) => (
          <button key={l} type="button" role="radio" aria-checked={label === l} onClick={() => setLabel(l)}
            className={`rounded-full border px-3 py-1 text-xs font-medium ${label === l ? 'border-human bg-human text-white' : 'border-line bg-surface hover:border-human/50'}`}>
            {t(`assess.label.${l}`)}
          </button>
        ))}
      </div>
      <textarea value={rationale} onChange={(e) => setRationale(e.target.value)} dir="auto" rows={3} placeholder={t('assess.rationale')}
        className="rounded-sm border border-line p-2.5 text-[13px] focus:border-primary focus:outline-none" />
      <div className="flex flex-wrap items-center gap-2">
        {run && <span className="text-[11px] text-ink-muted">{t('assess.basedOn', { ref: run.id.slice(-6) })}</span>}
        <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} dir="auto" placeholder={t('assess.reviewerName')} aria-label={t('assess.reviewerName')}
          className="ms-auto w-40 rounded-sm border border-line px-2 py-1 text-xs focus:border-primary focus:outline-none" />
        <Button disabled={!label || !rationale.trim() || add.isPending || usingMock}
          onClick={() => {
            if (!label) return
            const who = reviewer.trim() || 'local-user'
            localStorage.setItem('reviewerName', reviewer.trim())
            add.mutate({ revision: claim.revision, runId: run?.id ?? null, label, rationale, reviewer: who }, { onSuccess: () => { setLabel(''); setRationale('') } })
          }}>
          {t('assess.saveConclusion')}
        </Button>
      </div>
      {add.error instanceof ApiError && <p role="alert" className="text-xs text-danger">{add.error.code === 'revision_conflict' ? t('claims.edit.conflict') : t('common.error')}</p>}
      {data.length > 0 && (
        <ol className="flex flex-col divide-y divide-line rounded-sm border border-line">
          {data.map((c) => (
            <li key={c.id} className={`flex flex-col gap-1 p-3 text-xs ${c.supersededBy ? 'opacity-60' : ''}`}>
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge tone={LABEL_TONE[c.label]}>{t(`assess.label.${c.label}`)}</Badge>
                <span className="font-mono text-ink-muted" dir="ltr">rev {c.claimRevision}</span>
                {c.supersededBy && <Badge>{t('assess.superseded')}</Badge>}
                {c.stale && !c.supersededBy && <Badge tone="warning">{t('assess.conclusionStale')}</Badge>}
                <span className="ms-auto text-ink-muted">{c.reviewer} · {formatDateTime(c.createdAt, lng)}</span>
              </div>
              <p dir="auto">{c.rationale}</p>
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}
