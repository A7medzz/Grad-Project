// F07 — audience reactions to an explicit decision. A bounded sample from one source, never "public opinion".
// Sentiment (XLM-R) and stance toward the decision (local LLM) are separate; low confidence is shown apart from a
// confident "no clear position"; reviewer corrections sit beside the model output and never replace it.
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError, api, usingMock } from '../../api/client'
import {
  useCancelReactionAnalysis, useDeleteReactionCollection, useReactionAnalyses, useReactionAnalysis, useReactionModels, useReactionTargets,
  useReanalyseReactions, useReviewReaction, useSocialConnectors, useStartReactionCollection,
} from '../../api/hooks'
import type { Distribution, ReactionAnalysis, ReactionPost, ReasonGroup, Sentiment, SocialQuery, Stance } from '../../api/types'
import { Badge, Button, Card, Spinner, type Tone } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'
import { formatDateTime } from '../../lib/format'

const STANCES: Stance[] = ['support', 'oppose', 'no_clear_position']
const SENTIMENTS: Sentiment[] = ['positive', 'neutral', 'negative', 'mixed']
const STANCE_TONE: Record<string, Tone> = { support: 'success', oppose: 'danger', no_clear_position: 'neutral', uncertain: 'warning', off_target: 'neutral' }
const SENT_TONE: Record<string, Tone> = { positive: 'success', negative: 'danger', neutral: 'neutral', mixed: 'warning', uncertain: 'warning' }
const BAR: Record<string, string> = { support: 'bg-success', oppose: 'bg-danger', no_clear_position: 'bg-ink-muted/50', positive: 'bg-success', negative: 'bg-danger', neutral: 'bg-ink-muted/50', mixed: 'bg-warning' }
const CREDITS_PER_POST = 15
const CONTEXT_POSTS = 60          // up to 20 replies for each of the 3 most-replied posts
const SECONDS_PER_POST = 2.5      // measured: qwen2.5:7b on the RTX 4060, ~1.9–4 s per stance call
const busyState = (s: string) => s === 'queued' || s === 'waiting' || s === 'running'

export function ReactionsPage() {
  const { t, i18n } = useTranslation()
  const lng = i18n.resolvedLanguage ?? 'en'
  const { investigationId = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const { data: analyses = [] } = useReactionAnalyses(investigationId)
  const analysisId = params.get('analysis') ?? analyses[0]?.id
  const select = (id: string) => setParams({ analysis: id }, { replace: true })

  return (
    <div className="flex gap-6">
      <div className="flex w-105 shrink-0 flex-col gap-4">
        {usingMock && <p className="rounded-md bg-warning-soft p-3 text-xs text-warning">{t('claims.needsBackend')}</p>}
        <ModelsCard />
        <CollectForm investigationId={investigationId} onStarted={select} />
        {analyses.length > 0 && (
          <Card className="flex flex-col gap-1.5 p-4">
            <h3 className="text-xs font-semibold">{t('reactions.history')}</h3>
            {analyses.map((a) => (
              <button key={a.id} type="button" onClick={() => select(a.id)}
                className={`flex flex-col rounded-sm px-2.5 py-2 text-start text-xs ${a.id === analysisId ? 'bg-primary-soft' : 'hover:bg-surface-muted'}`}>
                <span className="line-clamp-1 font-medium" dir="auto">{a.target.decision}</span>
                <span className="text-ink-muted">
                  {t('reactions.revN', { n: a.targetRevision })} · {formatDateTime(a.createdAt, lng)} · {a.outcome ? t(`reactions.outcome.${a.outcome}`) : t(`reactions.state.${a.state}`)}
                  {a.stale && <> · <span className="text-warning">{t('reactions.staleShort')}</span></>}
                </span>
              </button>
            ))}
          </Card>
        )}
        <div className="flex gap-2.5 rounded-md bg-primary-soft p-3.5 text-xs leading-relaxed text-primary">
          <Icon name="info" className="mt-0.5" /><p>{t('reactions.notice')}</p>
        </div>
      </div>
      <section className="flex min-w-0 flex-1 flex-col gap-4" aria-live="polite">
        {analysisId ? <AnalysisView key={analysisId} investigationId={investigationId} analysisId={analysisId} lng={lng} onSelect={select} />
          : <Card className="border-dashed p-6 text-[13px] text-ink-muted">{t('reactions.idle')}</Card>}
      </section>
    </div>
  )
}

// ------------------------------------------------------------------ setup
function ModelsCard() {
  const { t } = useTranslation()
  const { data: models } = useReactionModels()
  const { data: social } = useSocialConnectors()
  if (usingMock) return null
  const c = social?.connectors[0]
  const row = (label: string, ok: boolean | undefined, detail: string) => (
    <li className="flex items-center gap-2">
      <span className={`size-2 rounded-full ${ok ? 'bg-success' : 'bg-warning'}`} aria-hidden="true" />
      <span className="font-medium">{label}</span>
      <span className="ms-auto truncate font-mono text-[10px] text-ink-muted" dir="ltr">{detail}</span>
    </li>
  )
  return (
    <Card className="flex flex-col gap-2 p-4 text-xs">
      <h3 className="font-semibold">{t('reactions.models.title')}</h3>
      <ul className="flex flex-col gap-1.5">
        {row(t('reactions.models.source'), c?.enabled, c ? (c.enabled ? c.label : t(`social.reason.${c.reason}`)) : '…')}
        {row(t('reactions.models.sentiment'), models?.sentiment.available, models ? (models.sentiment.available ? models.sentiment.model.split('/').pop()! : models.sentiment.reason) : '…')}
        {row(t('reactions.models.stance'), models?.stance.available, models ? (models.stance.available ? `${models.stance.model} · ${models.stance.promptVersion}` : models.stance.reason) : '…')}
      </ul>
      {social && <p className="text-ink-muted">{t('reactions.models.spent', { spent: social.spentTodayUsd.toFixed(4), cap: social.dailyCapUsd.toFixed(2) })}</p>}
    </Card>
  )
}

function CollectForm({ investigationId, onStarted }: { investigationId: string; onStarted: (id: string) => void }) {
  const { t } = useTranslation()
  const { data: targets = [] } = useReactionTargets(investigationId)
  const start = useStartReactionCollection(investigationId)
  const [targetId, setTargetId] = useState('')
  const [decision, setDecision] = useState('')
  const [context, setContext] = useState('')
  const [entities, setEntities] = useState('')
  const [langs, setLangs] = useState<Array<'ar' | 'en'>>(['ar', 'en'])
  const [since, setSince] = useState('')
  const [until, setUntil] = useState('')
  const [maxPosts, setMaxPosts] = useState(60)
  const [queries, setQueries] = useState<SocialQuery[]>([])
  const [planning, setPlanning] = useState(false)
  const target = targets.find((x) => x.id === targetId)
  const pickTarget = (id: string) => {
    setTargetId(id)
    const x = targets.find((y) => y.id === id)
    setDecision(x?.decision ?? ''); setContext(x?.context ?? ''); setEntities(x?.entities.join(', ') ?? '')
  }
  const toggleLang = (l: 'ar' | 'en') => setLangs((xs) => (xs.includes(l) ? (xs.length > 1 ? xs.filter((x) => x !== l) : xs) : [...xs, l]))
  const suggest = async () => {
    setPlanning(true)
    try { setQueries(await api.planSocialQueries(decision + (context ? ` ${context}` : ''), 'reactions', langs, since, until)) } finally { setPlanning(false) }
  }
  // Worst case: every requested post plus reply context is returned and classified.
  const worst = maxPosts + CONTEXT_POSTS
  const usd = ((worst * CREDITS_PER_POST) / 100_000).toFixed(4)
  const minutes = Math.max(1, Math.round((worst * SECONDS_PER_POST) / 60))
  const err = start.error instanceof ApiError ? start.error.code : null
  const entityList = entities.split(/[,،]/).map((e) => e.trim()).filter(Boolean)

  return (
    <Card className="flex flex-col gap-3 p-5">
      <h2 className="text-sm font-semibold">{t('reactions.new')}</h2>
      {targets.length > 0 && (
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-ink-muted">{t('reactions.target.pick')}</span>
          <select value={targetId} onChange={(e) => pickTarget(e.target.value)} className="rounded-sm border border-line bg-surface px-2 py-1.5">
            <option value="">{t('reactions.target.new')}</option>
            {targets.map((x) => <option key={x.id} value={x.id}>{x.decision.slice(0, 60)} ({t('reactions.revN', { n: x.revision })})</option>)}
          </select>
        </label>
      )}
      <label className="flex flex-col gap-1.5">
        <span className="text-[11px] font-medium tracking-wide text-ink-muted uppercase">{t('reactions.target.decision')}</span>
        <textarea value={decision} onChange={(e) => setDecision(e.target.value)} rows={2} dir="auto" placeholder={t('reactions.target.decisionPh')}
          className="rounded-sm border border-line p-2.5 text-[13px] focus:border-primary focus:outline-none" />
      </label>
      <p className="text-[11px] text-ink-muted">{t('reactions.target.decisionHint')}</p>
      <label className="flex flex-col gap-1 text-xs">
        <span className="text-ink-muted">{t('reactions.target.context')}</span>
        <input value={context} onChange={(e) => setContext(e.target.value)} dir="auto" placeholder={t('reactions.target.contextPh')}
          className="rounded-sm border border-line px-2 py-1.5 focus:border-primary focus:outline-none" />
      </label>
      <label className="flex flex-col gap-1 text-xs">
        <span className="text-ink-muted">{t('reactions.target.entities')}</span>
        <input value={entities} onChange={(e) => setEntities(e.target.value)} dir="auto" placeholder={t('reactions.target.entitiesPh')}
          className="rounded-sm border border-line px-2 py-1.5 focus:border-primary focus:outline-none" />
      </label>
      {target && (decision !== target.decision || context !== target.context) && <p className="rounded-sm bg-warning-soft p-2 text-[11px] text-warning">{t('reactions.target.willRevise', { n: target.revision + 1 })}</p>}
      <div className="flex flex-wrap items-end gap-2 text-xs">
        <fieldset className="flex gap-2"><legend className="sr-only">{t('social.languages')}</legend>
          {(['ar', 'en'] as const).map((l) => <label key={l} className="flex items-center gap-1"><input type="checkbox" checked={langs.includes(l)} onChange={() => toggleLang(l)} />{l.toUpperCase()}</label>)}
        </fieldset>
        <label className="flex flex-col gap-0.5"><span className="text-ink-muted">{t('compare.from')}</span><input type="date" value={since} onChange={(e) => setSince(e.target.value)} className="rounded-sm border border-line px-1.5 py-0.5" /></label>
        <label className="flex flex-col gap-0.5"><span className="text-ink-muted">{t('compare.to')}</span><input type="date" value={until} onChange={(e) => setUntil(e.target.value)} className="rounded-sm border border-line px-1.5 py-0.5" /></label>
        <label className="flex flex-col gap-0.5"><span className="text-ink-muted">{t('social.maxPosts')}</span>
          <input type="number" min={1} max={100} value={maxPosts} onChange={(e) => setMaxPosts(Math.max(1, Math.min(100, Number(e.target.value) || 1)))} className="w-20 rounded-sm border border-line px-1.5 py-0.5" /></label>
      </div>
      <p className="rounded-sm bg-surface-muted p-2 text-[11px] text-ink-muted">{t('reactions.estimate', { posts: worst, usd, minutes })}</p>
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center gap-2">
          <span className="text-xs font-medium">{t('social.queries')}</span>
          <Button variant="ghost" className="ms-auto" disabled={!decision.trim() || planning || usingMock} onClick={suggest}>{planning ? <Spinner /> : <Icon name="sparkle" size={12} />}{t('social.suggest')}</Button>
        </div>
        {queries.length === 0 && <p className="text-[11px] text-ink-muted">{t('social.queriesAuto')}</p>}
        {queries.map((q, i) => (
          <div key={i} className="flex items-center gap-1.5">
            <Badge>{(q.language ?? '?').toUpperCase()}</Badge>
            <input value={q.q} dir="auto" aria-label={t('social.queryN', { n: i + 1 })} onChange={(e) => setQueries(queries.map((x, j) => (j === i ? { ...x, q: e.target.value } : x)))}
              className="flex-1 rounded-sm border border-line px-2 py-1 font-mono text-[11px] focus:border-primary focus:outline-none" />
            <button type="button" aria-label={t('common.remove')} onClick={() => setQueries(queries.filter((_, j) => j !== i))} className="rounded p-1 text-ink-muted hover:bg-surface-muted"><Icon name="x" size={12} /></button>
          </div>
        ))}
      </div>
      {err && <p role="alert" className="text-xs text-danger">{t(`reactions.err.${err}`, { defaultValue: t(`social.msg.${err}`, { defaultValue: t('common.error') }) })}</p>}
      <Button disabled={!decision.trim() || start.isPending || usingMock}
        onClick={() => start.mutate({
          decision, context, entities: entityList.length ? entityList : null, targetId: targetId || null, revision: target?.revision ?? null,
          queries: queries.filter((q) => q.q.trim()).length ? queries.filter((q) => q.q.trim()) : null, languages: langs,
          since: since || null, until: until || null, maxPosts,
        }, { onSuccess: (r) => { setTargetId(r.target.id); onStarted(r.analysis.id) } })}>
        {start.isPending && <Spinner />}{t('reactions.run')}
      </Button>
    </Card>
  )
}

// ------------------------------------------------------------------ results
function AnalysisView({ investigationId, analysisId, lng, onSelect }: { investigationId: string; analysisId: string; lng: string; onSelect: (id: string) => void }) {
  const { t } = useTranslation()
  const { data: a } = useReactionAnalysis(investigationId, analysisId)
  const cancel = useCancelReactionAnalysis(investigationId)
  const reanalyse = useReanalyseReactions(investigationId)
  if (!a) return <p className="text-xs text-ink-muted">{t('common.loading')}</p>
  const running = busyState(a.state)
  const agg = a.aggregates
  const reviewed = agg.counts.reviewed > 0
  return (
    <>
      <Card className="flex flex-col gap-3 p-5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge tone="ai"><Icon name="sparkle" size={12} />{t('reactions.generated')}</Badge>
          <Badge>{t('reactions.revN', { n: a.targetRevision })}</Badge>
          {a.outcome && <Badge tone={a.outcome === 'ok' ? 'success' : a.outcome === 'error' || a.outcome === 'collection_unavailable' ? 'danger' : 'warning'}>{t(`reactions.outcome.${a.outcome}`)}</Badge>}
          <span className="ms-auto text-ink-muted">{formatDateTime(a.createdAt, lng)}</span>
        </div>
        <p className="source-text text-[15px] font-semibold" dir="auto">{a.target.decision}</p>
        {a.target.context && <p className="text-xs text-ink-muted" dir="auto">{a.target.context}</p>}
        {a.stale && (
          <div className="flex flex-wrap items-center gap-2 rounded-sm bg-warning-soft p-2.5 text-xs text-warning">
            <span>{t('reactions.stale')}</span>
            <Button variant="secondary" className="ms-auto" disabled={reanalyse.isPending}
              onClick={() => reanalyse.mutate({ targetId: a.targetId, collectionRunId: a.collectionRunId }, { onSuccess: (n) => onSelect(n.id) })}>
              {reanalyse.isPending && <Spinner />}{t('reactions.reanalyse')}
            </Button>
          </div>
        )}
        {running && (
          <div className="flex items-center gap-3 text-xs">
            <Spinner /><span>{t(a.messageKey ?? 'reactions.msg.queued')}</span>
            <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-muted"><span className="block h-full bg-primary transition-all" style={{ width: `${a.progress}%` }} /></span>
            <Button variant="ghost" onClick={() => cancel.mutate(a.id)}>{t('reactions.cancel')}</Button>
          </div>
        )}
        {!running && a.messageKey && a.outcome !== 'ok' && <p className="rounded-sm bg-warning-soft p-2.5 text-xs text-warning">{t(a.messageKey, { defaultValue: a.messageKey })}</p>}
        <p className="rounded-sm bg-primary-soft p-2.5 text-xs text-primary">
          {t('reactions.sampleNote', { n: agg.counts.eligible, source: a.collection?.connector ?? agg.source ?? '—',
            window: agg.window.since || agg.window.until ? `${agg.window.since ?? '…'} → ${agg.window.until ?? '…'}` : t('reactions.noWindow') })}
        </p>
      </Card>

      <Funnel a={a} />

      {(agg.stance.effective.n > 0 || agg.sentiment.effective.n > 0) && (
        <>
          {!agg.adequate && <p className="rounded-md bg-warning-soft p-3 text-xs text-warning">{t('reactions.inadequate', { n: agg.stance.effective.n, min: agg.minSample })}</p>}
          <div className="grid grid-cols-2 gap-4">
            <DistCard title={t('reactions.stanceTitle')} hint={t('reactions.stanceHint')} dist={agg.stance.effective} model={reviewed ? agg.stance.model : null}
              labels={STANCES} labelKey="reactions.stance" dim={!agg.adequate} />
            <DistCard title={t('reactions.sentimentTitle')} hint={t('reactions.sentimentHint')} dist={agg.sentiment.effective} model={reviewed ? agg.sentiment.model : null}
              labels={SENTIMENTS} labelKey="reactions.sentiment" dim={!agg.adequate} />
          </div>
          <CrossTable a={a} />
        </>
      )}

      {a.reasons.length > 0 && <Reasons a={a} />}
      {a.posts && a.posts.length > 0 && <PostInspector a={a} investigationId={investigationId} />}
      <Details a={a} investigationId={investigationId} />
    </>
  )
}

function Funnel({ a }: { a: ReactionAnalysis }) {
  const { t } = useTranslation()
  const c = a.aggregates.counts
  const step = (value: number, label: string, tone = 'text-ink') => (
    <div className="flex min-w-24 flex-col rounded-md border border-line p-2.5"><span className={`text-xl font-semibold ${tone}`}>{value}</span><span className="text-[11px] text-ink-muted">{label}</span></div>
  )
  return (
    <Card className="flex flex-col gap-3 p-5">
      <div className="flex items-center gap-2">
        <h3 className="text-sm font-semibold">{t('reactions.counts.title')}</h3>
        <Badge tone={a.aggregates.reconciled ? 'success' : 'danger'} className="ms-auto">{a.aggregates.reconciled ? t('reactions.counts.reconciled') : t('reactions.counts.notReconciled')}</Badge>
      </div>
      <div className="flex flex-wrap items-stretch gap-2 text-xs">
        {step(c.retrieved, t('reactions.counts.retrieved'))}
        <span className="self-center text-ink-muted" aria-hidden="true">→</span>
        {step(c.retweetsSkipped + c.duplicates, t('reactions.counts.copies'), 'text-warning')}
        {step(c.unrelated + c.excluded, t('reactions.counts.dropped'), 'text-ink-muted')}
        <span className="self-center text-ink-muted" aria-hidden="true">→</span>
        {step(c.eligible, t('reactions.counts.eligible'), 'text-primary')}
        <span className="self-center text-ink-muted" aria-hidden="true">→</span>
        {step(c.stance.classified, t('reactions.counts.stanceClassified'), 'text-success')}
        {step(c.stance.uncertain, t('reactions.counts.uncertain'), 'text-warning')}
        {step(c.stance.off_target, t('reactions.counts.offTarget'))}
        {c.stance.failed + c.stance.skipped_cap + c.stance.unavailable > 0 && step(c.stance.failed + c.stance.skipped_cap + c.stance.unavailable, t('reactions.counts.notClassified'), 'text-danger')}
      </div>
      <p className="text-[11px] text-ink-muted">{t('reactions.counts.sentimentLine', { classified: c.sentiment.classified, uncertain: c.sentiment.uncertain, unavailable: c.sentiment.unavailable })}</p>
    </Card>
  )
}

function DistCard<L extends string>({ title, hint, dist, model, labels, labelKey, dim }: {
  title: string; hint: string; dist: Distribution<L>; model: Distribution<L> | null; labels: L[]; labelKey: string; dim: boolean
}) {
  const { t } = useTranslation()
  const name = (l: string) => t(`${labelKey}.${l}`)
  return (
    <Card className="flex flex-col gap-2.5 p-4">
      <div><h3 className="text-sm font-semibold">{title}</h3><p className="text-[11px] text-ink-muted">{hint}</p></div>
      <div className={`flex h-3 overflow-hidden rounded-full bg-surface-muted ${dim ? 'opacity-50' : ''}`} role="img"
        aria-label={labels.map((l) => `${name(l)} ${dist.counts[l]}`).join(', ')}>
        {labels.map((l) => dist.counts[l] > 0 && <span key={l} className={BAR[l]} style={{ width: `${(dist.counts[l] / Math.max(1, dist.n)) * 100}%` }} />)}
      </div>
      <ul className="flex flex-col gap-1 text-xs">
        {labels.map((l) => (
          <li key={l} className="flex items-center gap-2">
            <span className={`size-2 rounded-full ${BAR[l]}`} aria-hidden="true" />
            <span>{name(l)}</span>
            <span className="ms-auto font-mono" dir="ltr">{dist.counts[l]}{!dim && dist.shares[l] != null && <span className="text-ink-muted"> · {Math.round(dist.shares[l]! * 100)}%</span>}</span>
            {model && model.counts[l] !== dist.counts[l] && <span className="font-mono text-[10px] text-ink-muted" dir="ltr" title={t('reactions.modelSaid')}>({t('reactions.modelShort')} {model.counts[l]})</span>}
          </li>
        ))}
      </ul>
      <p className="text-[11px] text-ink-muted">{t('reactions.denominator', { n: dist.n })}</p>
    </Card>
  )
}

function CrossTable({ a }: { a: ReactionAnalysis }) {
  const { t } = useTranslation()
  const x = a.aggregates.sentimentByStance
  const langs = Object.entries(a.aggregates.stanceByLanguage)
  return (
    <Card className="flex flex-col gap-3 p-5">
      <div><h3 className="text-sm font-semibold">{t('reactions.cross.title')}</h3><p className="text-[11px] text-ink-muted">{t('reactions.cross.hint')}</p></div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-surface-muted text-ink-muted">
            <tr><th scope="col" className="px-3 py-2 text-start font-medium">{t('reactions.cross.sentiment')}</th>
              {STANCES.map((s) => <th key={s} scope="col" className="px-3 py-2 text-end font-medium">{t(`reactions.stance.${s}`)}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-line">
            {SENTIMENTS.map((se) => (
              <tr key={se}><th scope="row" className="px-3 py-1.5 text-start font-normal"><Badge tone={SENT_TONE[se]}>{t(`reactions.sentiment.${se}`)}</Badge></th>
                {STANCES.map((st) => <td key={st} className={`px-3 py-1.5 text-end font-mono ${(se === 'negative' && st === 'support') || (se === 'positive' && st === 'oppose') ? 'font-semibold text-primary' : ''}`} dir="ltr">{x[se]?.[st] ?? 0}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {langs.length > 1 && (
        <div className="flex flex-wrap gap-3 text-xs">
          {langs.map(([l, d]) => (
            <span key={l} className="rounded-sm border border-line px-2 py-1">
              <span className="font-semibold">{l.toUpperCase()}</span>{' '}
              {STANCES.map((s) => `${t(`reactions.stance.${s}`)} ${d.counts[s]}`).join(' · ')} <span className="text-ink-muted">(n={d.n})</span>
            </span>
          ))}
        </div>
      )}
    </Card>
  )
}

function Reasons({ a }: { a: ReactionAnalysis }) {
  const { t } = useTranslation()
  const posts = useMemo(() => Object.fromEntries((a.posts ?? []).map((p) => [p.id, p])), [a.posts])
  return (
    <Card className="flex flex-col gap-3 p-5">
      <div><h3 className="text-sm font-semibold">{t('reactions.reasons.title')}</h3><p className="text-[11px] text-ink-muted">{t('reactions.reasons.hint', { n: a.positionedPosts })}</p></div>
      <ul className="flex flex-col gap-2.5">
        {a.reasons.slice(0, 12).map((g) => <ReasonRow key={g.id} g={g} posts={posts} />)}
      </ul>
    </Card>
  )
}

function ReasonRow({ g, posts }: { g: ReasonGroup; posts: Record<string, ReactionPost> }) {
  const { t } = useTranslation()
  return (
    <li className="rounded-md border border-line p-3">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="font-mono text-[10px] text-ink-muted">{g.id}</span>
        <span className="text-[13px] font-semibold" dir="auto">{g.label}</span>
        <span className="ms-auto">{t('reactions.reasons.posts', { count: g.posts.length })}{g.share != null && <> · <bdi className="font-mono">{Math.round(g.share * 100)}%</bdi></>}</span>
      </div>
      <div className="mt-1 flex flex-wrap gap-1">
        {(['support', 'oppose'] as const).map((s) => g.byStance[s] > 0 && <Badge key={s} tone={STANCE_TONE[s]}>{t(`reactions.stance.${s}`)} {g.byStance[s]}</Badge>)}
        {g.phrases.length > 1 && <span className="text-[11px] text-ink-muted" dir="auto">{t('reactions.reasons.alsoPhrased')} {g.phrases.slice(1, 4).join(' · ')}</span>}
      </div>
      <ul className="mt-2 flex flex-col gap-1">
        {g.examples.map((ex, i) => (
          <li key={`${ex.post}-${i}`} className="border-s-2 border-line ps-2 text-xs">
            <a href={`#post-${ex.post}`} className="source-text hover:underline" dir="auto">“{ex.phrase || ex.evidence || posts[ex.post]?.text.slice(0, 160)}”</a>
            {posts[ex.post]?.author.handle && <span className="ms-1 text-ink-muted">@{posts[ex.post].author.handle}</span>}
          </li>
        ))}
      </ul>
    </li>
  )
}

type PostFilter = 'all' | Stance | 'uncertain' | 'off_target' | 'reviewed'

function PostInspector({ a, investigationId }: { a: ReactionAnalysis; investigationId: string }) {
  const { t } = useTranslation()
  const [f, setF] = useState<PostFilter>('all')
  const posts = a.posts ?? []
  const eff = (p: ReactionPost) => p.review.stance?.label ?? p.prediction.stance
  const filters: PostFilter[] = ['all', 'support', 'oppose', 'no_clear_position', 'uncertain', 'off_target', 'reviewed']
  const count = (k: PostFilter) => posts.filter((p) => k === 'all' || (k === 'reviewed' ? !!(p.review.stance || p.review.sentiment) : eff(p) === k)).length
  const shown = posts.filter((p) => f === 'all' || (f === 'reviewed' ? !!(p.review.stance || p.review.sentiment) : eff(p) === f))
  return (
    <Card className="flex flex-col gap-3 p-5">
      <div><h3 className="text-sm font-semibold">{t('reactions.posts.title')}</h3><p className="text-[11px] text-ink-muted">{t('reactions.posts.hint')}</p></div>
      <div className="flex flex-wrap gap-1">
        {filters.map((k) => (
          <button key={k} type="button" aria-pressed={f === k} onClick={() => setF(k)}
            className={`rounded-full border px-2.5 py-1 text-xs ${f === k ? 'border-primary bg-primary-soft text-primary' : 'border-line hover:bg-surface-muted'}`}>
            {k === 'all' || k === 'reviewed' ? t(`reactions.posts.${k}`) : t(`reactions.stance.${k}`)} <span className="font-mono text-[10px]">{count(k)}</span>
          </button>
        ))}
      </div>
      <ul className="flex flex-col gap-2.5">{shown.map((p) => <PostCard key={p.id} p={p} a={a} investigationId={investigationId} />)}</ul>
    </Card>
  )
}

function PostCard({ p, a, investigationId }: { p: ReactionPost; a: ReactionAnalysis; investigationId: string }) {
  const { t } = useTranslation()
  const review = useReviewReaction(investigationId, a.id)
  const [open, setOpen] = useState(false)
  const [note, setNote] = useState('')
  const pr = p.prediction
  const stance = p.review.stance?.label ?? pr.stance
  const sentiment = p.review.sentiment?.label ?? pr.sentiment
  const parent = p.contextOf ? (a.posts ?? []).find((x) => x.id === p.contextOf) : null
  const flags = Object.entries(pr.flags).filter(([k, v]) => v && k !== 'evidenceNotInPost').map(([k]) => k)
  const save = (field: 'sentiment' | 'stance', label: string | null) => review.mutate({ postId: p.id, field, label, note })
  return (
    <li id={`post-${p.id}`} className="rounded-md border border-line p-3 text-xs">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="font-medium">{p.author.name ?? p.author.handle}</span>
        {p.author.handle && <span className="text-ink-muted" dir="ltr">@{p.author.handle}</span>}
        {p.isReply && <Badge>{t('reactions.posts.reply')}</Badge>}
        <span className="ms-auto flex items-center gap-1.5">
          {p.url && <a href={p.url} target="_blank" rel="noreferrer" className="text-primary hover:underline">{t('reactions.posts.open')}</a>}
        </span>
      </div>
      {parent && <p className="mt-1.5 border-s-2 border-line ps-2 text-ink-muted" dir="auto">{t('reactions.posts.replyingTo')} {parent.text.slice(0, 200)}</p>}
      {pr.flags.missingParent && <p className="mt-1.5 text-warning">{t('reactions.posts.missingParent')}</p>}
      <p className="source-text mt-1.5 text-[13px] leading-relaxed" dir="auto">{highlight(p.text, pr.evidence)}</p>
      {p.quoted?.text && <p className="mt-1.5 rounded-sm bg-surface-muted p-2 text-ink-muted" dir="auto">{t('reactions.posts.quoted', { author: p.quoted.author ?? '?' })} {p.quoted.text}</p>}
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <span className="text-ink-muted">{t('reactions.posts.stance')}</span>
        {stance ? <Badge tone={STANCE_TONE[stance] ?? 'neutral'}>{t(`reactions.stance.${stance}`)}</Badge> : <Badge>{t(`reactions.status.${pr.stanceStatus}`)}</Badge>}
        {pr.stanceConfidence != null && !p.review.stance && <span className="font-mono text-[10px] text-ink-muted" dir="ltr">{Math.round(pr.stanceConfidence * 100)}%</span>}
        {pr.abstainReason && !p.review.stance && <span className="text-warning">{t(`reactions.abstain.${pr.abstainReason}`)}</span>}
        <span className="ms-3 text-ink-muted">{t('reactions.posts.sentiment')}</span>
        {sentiment ? <Badge tone={SENT_TONE[sentiment] ?? 'neutral'}>{t(`reactions.sentiment.${sentiment}`)}</Badge> : <Badge>{t(`reactions.status.${pr.sentimentStatus}`)}</Badge>}
        {flags.map((k) => <Badge key={k} tone="warning">{t(`reactions.flag.${k}`)}</Badge>)}
        {(p.review.stance || p.review.sentiment) && <Badge tone="human"><Icon name="check" size={11} />{t('reactions.posts.reviewed')}</Badge>}
      </div>
      {(p.review.stance || p.review.sentiment) && (
        <p className="mt-1 text-[11px] text-ink-muted">
          {p.review.stance && t('reactions.posts.modelSaid', { field: t('reactions.posts.stance'), label: pr.stance ? t(`reactions.stance.${pr.stance}`) : '—' })}{' '}
          {p.review.sentiment && t('reactions.posts.modelSaid', { field: t('reactions.posts.sentiment'), label: pr.sentiment ? t(`reactions.sentiment.${pr.sentiment}`) : '—' })}
          {(p.review.stance?.note || p.review.sentiment?.note) && <> · <span dir="auto">{p.review.stance?.note || p.review.sentiment?.note}</span></>}
        </p>
      )}
      {pr.reasons.length > 0 && <p className="mt-1 text-[11px]"><span className="text-ink-muted">{t('reactions.posts.reasons')}</span> <span dir="auto">{pr.reasons.join(' · ')}</span></p>}
      <button type="button" className="mt-1.5 text-[11px] text-primary hover:underline" aria-expanded={open} onClick={() => setOpen(!open)}>{t('reactions.posts.correct')}</button>
      {open && (
        <div className="mt-2 flex flex-wrap items-end gap-2 rounded-sm bg-surface-muted p-2.5">
          <label className="flex flex-col gap-0.5"><span className="text-ink-muted">{t('reactions.posts.stance')}</span>
            <select value={p.review.stance?.label ?? ''} disabled={review.isPending} onChange={(e) => save('stance', e.target.value || null)} className="rounded-sm border border-line bg-surface px-1.5 py-1">
              <option value="">{t('reactions.posts.useModel')}</option>
              {[...STANCES, 'off_target'].map((s) => <option key={s} value={s}>{t(`reactions.stance.${s}`)}</option>)}
            </select></label>
          <label className="flex flex-col gap-0.5"><span className="text-ink-muted">{t('reactions.posts.sentiment')}</span>
            <select value={p.review.sentiment?.label ?? ''} disabled={review.isPending} onChange={(e) => save('sentiment', e.target.value || null)} className="rounded-sm border border-line bg-surface px-1.5 py-1">
              <option value="">{t('reactions.posts.useModel')}</option>
              {SENTIMENTS.map((s) => <option key={s} value={s}>{t(`reactions.sentiment.${s}`)}</option>)}
            </select></label>
          <label className="flex min-w-48 flex-1 flex-col gap-0.5"><span className="text-ink-muted">{t('reactions.posts.note')}</span>
            <input value={note} onChange={(e) => setNote(e.target.value)} dir="auto" className="rounded-sm border border-line bg-surface px-1.5 py-1" /></label>
          {review.isPending && <Spinner />}
        </div>
      )}
    </li>
  )
}

function highlight(text: string, span: string | null) {
  if (!span) return text
  const i = text.indexOf(span)
  if (i < 0) return text
  return <>{text.slice(0, i)}<mark className="rounded bg-ai-soft px-0.5">{span}</mark>{text.slice(i + span.length)}</>
}

function Details({ a, investigationId }: { a: ReactionAnalysis; investigationId: string }) {
  const { t } = useTranslation()
  const del = useDeleteReactionCollection(investigationId)
  const [armed, setArmed] = useState(false)
  const u = a.usage
  const avg = u.stanceCalls ? Math.round((u.stanceLatencyMs ?? 0) / u.stanceCalls / 100) / 10 : null
  return (
    <Card className="flex flex-col gap-2 p-5 text-xs">
      <h3 className="text-sm font-semibold">{t('reactions.details.title')}</h3>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt className="text-ink-muted">{t('reactions.details.sentimentModel')}</dt><dd className="font-mono" dir="ltr">{a.sentimentModel ?? t('reactions.details.none')}</dd>
        <dt className="text-ink-muted">{t('reactions.details.stanceModel')}</dt><dd className="font-mono" dir="ltr">{a.stanceModel ? `${a.stanceModel} · ${a.promptVersion}` : t('reactions.details.none')}</dd>
        <dt className="text-ink-muted">{t('reactions.details.thresholds')}</dt>
        <dd dir="ltr" className="font-mono">stance ≥ {a.config.stanceMinConfidence} · sentiment ≥ {a.config.sentimentMin} · mixed ≥ {a.config.mixedMin} · n ≥ {a.config.minSample}</dd>
        <dt className="text-ink-muted">{t('reactions.details.timing')}</dt>
        <dd>{t('reactions.details.timingValue', { calls: u.stanceCalls ?? 0, avg: avg ?? '—', failures: u.stanceFailures ?? 0, sentMs: u.sentimentMs ?? 0 })}</dd>
        {a.collection && <><dt className="text-ink-muted">{t('reactions.details.cost')}</dt>
          <dd dir="ltr" className="font-mono">${(a.collection.cost.usd ?? 0).toFixed(4)} · {a.collection.cost.calls ?? 0} calls · {a.collection.cost.credits ?? 0} credits</dd></>}
        {a.collection && <><dt className="text-ink-muted">{t('reactions.details.queries')}</dt>
          <dd><ul>{a.collection.queries.map((q, i) => <li key={i} className="font-mono text-[11px]" dir="auto">{q.q}</li>)}</ul></dd></>}
      </dl>
      {a.errors.length > 0 && <ul className="text-danger">{a.errors.map((e, i) => <li key={i}>{e.stage}: {e.code}</li>)}</ul>}
      <div className="mt-1 flex flex-wrap items-center gap-2 border-t border-line pt-3">
        <Link to={`../social?run=${a.collectionRunId}`} className="text-primary hover:underline">{t('reactions.details.rawCollection')}</Link>
        <Button variant="ghost" className="ms-auto text-danger" disabled={del.isPending}
          onClick={() => (armed ? del.mutate(a.collectionRunId) : setArmed(true))} onBlur={() => setArmed(false)}>
          {del.isPending && <Spinner />}{armed ? t('reactions.details.deleteConfirm') : t('reactions.details.delete')}
        </Button>
      </div>
      <p className="text-[11px] text-ink-muted">{t('reactions.details.deleteHint')}</p>
    </Card>
  )
}
