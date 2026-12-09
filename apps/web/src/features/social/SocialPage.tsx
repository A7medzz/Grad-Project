// Social connectors — one place to collect public posts for F05 (evidence leads), F06 (same-event coverage)
// and F07 (reactions to a decision). Collected posts stay private to the investigation; importing one makes it a
// citable document with an explicit role. Counts reconcile at every stage (retrieved → skipped → eligible).
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError, api, usingMock } from '../../api/client'
import { useImportSocialPost, useSocialConnectors, useSocialSearch, useSocialSearches, useStartSocialSearch } from '../../api/hooks'
import type { SocialPost, SocialPurpose, SocialQuery, SocialRun } from '../../api/types'
import { Badge, Button, Card, Segmented, Spinner, type Tone } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'
import { dirFor, formatDateTime } from '../../lib/format'

const PURPOSES: SocialPurpose[] = ['evidence', 'coverage', 'reactions']
const STATUS_TONE: Record<SocialPost['status'], Tone> = { eligible: 'success', duplicate: 'warning', unrelated: 'neutral', excluded: 'neutral' }
const DEFAULT_ROLE: Record<SocialPurpose, string> = { evidence: 'candidate_evidence', coverage: 'claim_source', reactions: 'reaction' }

export function SocialPage() {
  const { t, i18n } = useTranslation()
  const lng = i18n.resolvedLanguage ?? 'en'
  const { investigationId = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const { data: runs = [] } = useSocialSearches(investigationId)
  const runId = params.get('run') ?? runs[0]?.id

  return (
    <div className="flex gap-6">
      <div className="flex w-105 shrink-0 flex-col gap-4">
        <ConnectorCard />
        <SearchForm investigationId={investigationId} initialPurpose={(params.get('purpose') as SocialPurpose) || 'evidence'} initialText={params.get('text') ?? ''}
          onStarted={(id) => setParams({ run: id }, { replace: true })} />
        {runs.length > 0 && (
          <Card className="flex flex-col gap-1.5 p-4">
            <h3 className="text-xs font-semibold">{t('social.history')}</h3>
            {runs.map((r) => (
              <button key={r.id} type="button" onClick={() => setParams({ run: r.id }, { replace: true })}
                className={`flex flex-col rounded-sm px-2.5 py-2 text-start text-xs ${r.id === runId ? 'bg-primary-soft' : 'hover:bg-surface-muted'}`}>
                <span className="flex items-center gap-1.5"><Badge>{t(`social.purpose.${r.purpose}`)}</Badge><span className="line-clamp-1 font-medium" dir="auto">{r.targetText}</span></span>
                <span className="text-ink-muted">{formatDateTime(r.createdAt, lng)} · {r.outcome ? t(`social.outcome.${r.outcome}`) : t(`compare.state.${r.state}`)} · {t('social.nEligible', { count: r.counts.eligible ?? 0 })}</span>
              </button>
            ))}
          </Card>
        )}
      </div>
      <section className="flex min-w-0 flex-1 flex-col gap-4" aria-live="polite">
        {runId ? <RunView key={runId} investigationId={investigationId} runId={runId} lng={lng} /> : <Card className="border-dashed p-6 text-[13px] text-ink-muted">{t('social.idle')}</Card>}
      </section>
    </div>
  )
}

function ConnectorCard() {
  const { t } = useTranslation()
  const { data, isError } = useSocialConnectors()
  const c = data?.connectors[0]
  if (usingMock) return <p className="rounded-md bg-warning-soft p-3 text-xs text-warning">{t('claims.needsBackend')}</p>
  if (isError) return <p className="rounded-md bg-danger-soft p-3 text-xs text-danger">{t('common.error')}</p>
  if (!c) return null
  return (
    <Card className="flex flex-col gap-2 p-4 text-xs">
      <div className="flex items-center gap-2">
        <span className={`size-2 rounded-full ${c.enabled ? 'bg-success' : 'bg-warning'}`} aria-hidden="true" />
        <span className="font-semibold">{c.label}</span>
        <Badge tone={c.enabled ? 'success' : 'warning'} className="ms-auto">{c.enabled ? t('social.enabled') : t(`social.reason.${c.reason}`)}</Badge>
      </div>
      {!c.enabled && c.reason === 'missing_key' && (
        <div className="rounded-sm bg-warning-soft p-2.5 text-warning">
          <p>{t('social.keyHelp')}</p>
          <code className="mt-1 block rounded bg-surface px-2 py-1 font-mono text-[11px] text-ink" dir="ltr">setx TWITTERAPI_IO_KEY "your-key"</code>
          <p className="mt-1">{t('social.keyRestart')}</p>
        </div>
      )}
      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-ink-muted">
        <dt>{t('social.spent')}</dt><dd className="text-end font-mono text-ink" dir="ltr">${data.spentTodayUsd.toFixed(4)} / ${data.dailyCapUsd.toFixed(2)}</dd>
        <dt>{t('social.price')}</dt><dd className="text-end font-mono text-ink" dir="ltr">${c.pricing.usdPer1000Posts} / 1k</dd>
        <dt>{t('social.caps')}</dt><dd className="text-end text-ink">{t('social.capsValue', { posts: c.caps.maxPostsPerRun, calls: c.caps.maxCallsPerRun })}</dd>
      </dl>
      <p className="text-[11px] text-ink-muted">{t('social.terms')}</p>
    </Card>
  )
}

function SearchForm({ investigationId, initialPurpose, initialText, onStarted }: { investigationId: string; initialPurpose: SocialPurpose; initialText: string; onStarted: (id: string) => void }) {
  const { t } = useTranslation()
  const start = useStartSocialSearch(investigationId)
  const [purpose, setPurpose] = useState<SocialPurpose>(PURPOSES.includes(initialPurpose) ? initialPurpose : 'evidence')
  const [text, setText] = useState(initialText)
  const [langs, setLangs] = useState<Array<'ar' | 'en'>>(['ar', 'en'])
  const [since, setSince] = useState('')
  const [until, setUntil] = useState('')
  const [maxPosts, setMaxPosts] = useState(40)
  const [queries, setQueries] = useState<SocialQuery[]>([])
  const [planning, setPlanning] = useState(false)
  const suggest = async () => {
    setPlanning(true)
    try { setQueries(await api.planSocialQueries(text, purpose, langs, since, until)) } finally { setPlanning(false) }
  }
  const toggleLang = (l: 'ar' | 'en') => setLangs((xs) => (xs.includes(l) ? (xs.length > 1 ? xs.filter((x) => x !== l) : xs) : [...xs, l]))
  const err = start.error instanceof ApiError ? start.error.code : null

  return (
    <Card className="flex flex-col gap-3 p-5">
      <h2 className="text-sm font-semibold">{t('social.newSearch')}</h2>
      <Segmented<SocialPurpose> label={t('social.purposeLabel')} value={purpose} onChange={setPurpose}
        options={PURPOSES.map((p) => ({ value: p, label: t(`social.purpose.${p}`) }))} />
      <p className="text-[11px] text-ink-muted">{t(`social.purposeHint.${purpose}`)}</p>
      {purpose === 'reactions' && <Link to="../reactions" className="rounded-sm bg-primary-soft p-2 text-[11px] text-primary hover:underline">{t('social.reactionsLink')}</Link>}
      <label className="flex flex-col gap-1.5">
        <span className="text-[11px] font-medium tracking-wide text-ink-muted uppercase">{t(`social.target.${purpose}`)}</span>
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} dir="auto" placeholder={t(`social.targetPlaceholder.${purpose}`)}
          className="rounded-sm border border-line p-2.5 text-[13px] focus:border-primary focus:outline-none" />
      </label>
      <div className="flex flex-wrap items-end gap-2 text-xs">
        <fieldset className="flex gap-2"><legend className="sr-only">{t('social.languages')}</legend>
          {(['ar', 'en'] as const).map((l) => <label key={l} className="flex items-center gap-1"><input type="checkbox" checked={langs.includes(l)} onChange={() => toggleLang(l)} />{l.toUpperCase()}</label>)}
        </fieldset>
        <label className="flex flex-col gap-0.5"><span className="text-ink-muted">{t('compare.from')}</span><input type="date" value={since} onChange={(e) => setSince(e.target.value)} className="rounded-sm border border-line px-1.5 py-0.5" /></label>
        <label className="flex flex-col gap-0.5"><span className="text-ink-muted">{t('compare.to')}</span><input type="date" value={until} onChange={(e) => setUntil(e.target.value)} className="rounded-sm border border-line px-1.5 py-0.5" /></label>
        <label className="flex flex-col gap-0.5"><span className="text-ink-muted">{t('social.maxPosts')}</span>
          <input type="number" min={1} max={500} value={maxPosts} onChange={(e) => setMaxPosts(Math.max(1, Math.min(500, Number(e.target.value) || 1)))} className="w-20 rounded-sm border border-line px-1.5 py-0.5" /></label>
      </div>
      <p className="text-[11px] text-ink-muted" dir="auto">{t('social.estimate', { usd: ((maxPosts * 15 + 15 * 3) / 100000).toFixed(4) })}</p>
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center gap-2">
          <span className="text-xs font-medium">{t('social.queries')}</span>
          <Button variant="ghost" className="ms-auto" disabled={!text.trim() || planning || usingMock} onClick={suggest}>{planning ? <Spinner /> : <Icon name="sparkle" size={12} />}{t('social.suggest')}</Button>
        </div>
        {queries.length === 0 && <p className="text-[11px] text-ink-muted">{t('social.queriesAuto')}</p>}
        {queries.map((q, i) => (
          <div key={i} className="flex flex-col gap-0.5">
            <div className="flex items-center gap-1.5">
              <Badge>{(q.language ?? '?').toUpperCase()}</Badge>
              <input value={q.q} dir="auto" onChange={(e) => setQueries(queries.map((x, j) => (j === i ? { ...x, q: e.target.value } : x)))} aria-label={t('social.queryN', { n: i + 1 })}
                className="flex-1 rounded-sm border border-line px-2 py-1 font-mono text-[11px] focus:border-primary focus:outline-none" />
              <button type="button" aria-label={t('common.remove')} onClick={() => setQueries(queries.filter((_, j) => j !== i))} className="rounded p-1 text-ink-muted hover:bg-surface-muted"><Icon name="x" size={12} /></button>
            </div>
            {q.note && <p className="text-[10px] text-warning">{t('social.crossNote')}</p>}
          </div>
        ))}
        {queries.length > 0 && queries.length < 6 && <Button variant="ghost" className="self-start" onClick={() => setQueries([...queries, { q: '', language: langs[0] }])}><Icon name="plus" size={12} />{t('social.addQuery')}</Button>}
      </div>
      {err && <p role="alert" className="text-xs text-danger">{t(`social.msg.${err}`, { defaultValue: t('common.error') })}</p>}
      <Button disabled={!text.trim() || start.isPending || usingMock}
        onClick={() => start.mutate({ purpose, targetText: text, queries: queries.filter((q) => q.q.trim()).length ? queries.filter((q) => q.q.trim()) : undefined,
          languages: langs, since: since || null, until: until || null, maxPosts, includeContext: purpose === 'reactions' }, { onSuccess: (r) => onStarted(r.id) })}>
        {start.isPending && <Spinner />}{t('social.run')}
      </Button>
    </Card>
  )
}

function RunView({ investigationId, runId, lng }: { investigationId: string; runId: string; lng: string }) {
  const { t } = useTranslation()
  const { data: run } = useSocialSearch(investigationId, runId)
  const [filter, setFilter] = useState<'eligible' | 'all'>('eligible')
  if (!run) return <p className="text-xs text-ink-muted">{t('common.loading')}</p>
  const busy = run.state === 'queued' || run.state === 'running'
  const posts = (run.posts ?? []).filter((p) => filter === 'all' || p.status === 'eligible')
  const main = posts.filter((p) => !p.contextOf)
  const ctx = posts.filter((p) => p.contextOf)
  return (
    <>
      <Card className="flex flex-col gap-3 p-5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge>{t(`social.purpose.${run.purpose}`)}</Badge>
          {run.outcome && <Badge tone={run.outcome === 'ok' ? 'success' : run.outcome === 'unavailable' || run.outcome === 'error' ? 'danger' : 'warning'}>{t(`social.outcome.${run.outcome}`)}</Badge>}
          <span className="ms-auto text-ink-muted">{formatDateTime(run.createdAt, lng)}</span>
        </div>
        <p className="source-text text-[15px] font-semibold" dir="auto">{run.targetText}</p>
        {busy && <p className="flex items-center gap-2 text-xs text-ink-muted"><Spinner />{t(run.messageKey ?? 'social.msg.queued')}</p>}
        {!busy && run.messageKey && run.outcome !== 'ok' && <p className="rounded-sm bg-warning-soft p-2.5 text-xs text-warning">{t(run.messageKey, { defaultValue: run.messageKey })}</p>}
        <Counts run={run} />
        <details className="text-xs">
          <summary className="cursor-pointer text-ink-muted">{t('social.queriesUsed', { count: run.queries.length })}</summary>
          <ul className="mt-1 flex flex-col gap-0.5">{run.queries.map((q, i) => <li key={i} className="font-mono text-[11px]" dir="auto">{q.q}</li>)}</ul>
          {run.errors.length > 0 && <ul className="mt-2 flex flex-col gap-0.5 text-danger">{run.errors.map((e, i) => <li key={i}>{e.stage}: {e.code}</li>)}</ul>}
        </details>
        {run.purpose === 'reactions' && <p className="rounded-sm bg-primary-soft p-2.5 text-xs text-primary">{t('social.reactionsNote')}</p>}
      </Card>
      {(run.posts ?? []).length > 0 && (
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold">{t('social.posts')}</h3>
          <span className="ms-auto">
            <Segmented<'eligible' | 'all'> label={t('social.postFilter')} value={filter} onChange={setFilter}
              options={[{ value: 'eligible', label: t('social.filter.eligible', { count: run.counts.eligible ?? 0 }) }, { value: 'all', label: t('social.filter.all', { count: run.posts!.length }) }]} />
          </span>
        </div>
      )}
      {main.map((p) => <PostCard key={p.id} p={p} run={run} investigationId={investigationId} lng={lng} />)}
      {ctx.length > 0 && <h3 className="text-sm font-semibold">{t('social.context', { count: ctx.length })}</h3>}
      {ctx.map((p) => <PostCard key={p.id} p={p} run={run} investigationId={investigationId} lng={lng} />)}
      {!busy && run.outcome === 'no_results' && <Card className="border-dashed p-4 text-xs text-ink-muted">{t('social.noResults')}</Card>}
    </>
  )
}

function Counts({ run }: { run: SocialRun }) {
  const { t } = useTranslation()
  const c = run.counts
  const rows: Array<[string, number | undefined, string]> = [
    ['retrieved', c.retrieved, ''], ['retweetsSkipped', c.retweetsSkipped, 'text-ink-muted'], ['duplicates', c.duplicates, 'text-warning'],
    ['unrelated', c.unrelated, 'text-ink-muted'], ['eligible', c.eligible, 'text-success font-semibold'],
  ]
  if (run.includeContext) rows.push(['context', c.context, ''])
  return (
    <div className="flex flex-wrap items-stretch gap-1.5 text-xs">
      {rows.map(([k, v, cls]) => (
        <div key={k} className="min-w-20 rounded-sm border border-line px-2.5 py-1.5">
          <p className={`text-lg ${cls}`}>{v ?? 0}</p><p className="text-[11px] text-ink-muted">{t(`social.count.${k}`)}</p>
        </div>
      ))}
      <div className="ms-auto rounded-sm border border-line px-2.5 py-1.5 text-end">
        <p className="font-mono text-lg" dir="ltr">${(run.cost.usd ?? 0).toFixed(4)}</p>
        <p className="text-[11px] text-ink-muted">{t('social.cost', { calls: run.cost.calls ?? 0 })}{c.capReached ? ` · ${t('social.capReached')}` : ''}</p>
      </div>
    </div>
  )
}

function PostCard({ p, run, investigationId, lng }: { p: SocialPost; run: SocialRun; investigationId: string; lng: string }) {
  const { t } = useTranslation()
  const imp = useImportSocialPost(investigationId, run.id)
  const [role, setRole] = useState(DEFAULT_ROLE[run.purpose])
  return (
    <Card className={`flex flex-col gap-2 p-4 ${p.status !== 'eligible' ? 'opacity-70' : ''} ${p.contextOf ? 'ms-6' : ''}`}>
      <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
        <span className="font-medium text-ink" dir="ltr">@{p.author.handle ?? '?'}</span>
        {p.author.name && <bdi>{p.author.name}</bdi>}
        {p.author.verified && <Badge tone="primary">{t('social.verified')}</Badge>}
        <Badge tone={STATUS_TONE[p.status]}>{t(`social.status.${p.status}`)}</Badge>
        {p.statusReason && p.status !== 'eligible' && <span>{t(`social.why.${p.statusReason}`, { of: p.duplicateOf })}</span>}
        {p.isReply && <Badge>{t('social.reply')}</Badge>}
        <span className="ms-auto">{p.createdAt ? formatDateTime(p.createdAt, lng) : t('search.dateUnknown')} · {p.language.toUpperCase()}</span>
      </div>
      <p className="source-text text-[14px] whitespace-pre-line" dir={dirFor(p.language)}>{p.text}</p>
      {p.quoted && (
        <blockquote className="rounded-sm border-s-2 border-line bg-surface-muted p-2 text-xs">
          <span className="text-ink-muted">{t('social.quoted', { who: p.quoted.author ?? '?' })}</span>
          <p dir="auto">{p.quoted.text}</p>
        </blockquote>
      )}
      <div className="flex flex-wrap items-center gap-3 text-[11px] text-ink-muted">
        <span title={t('social.metricsTip')}>♥ {p.metrics.likeCount ?? 0} · ↻ {p.metrics.retweetCount ?? 0} · 💬 {p.metrics.replyCount ?? 0}</span>
        {p.relevance != null && <span className="font-mono" dir="ltr">rel {p.relevance.toFixed(2)}</span>}
        {p.url && <a href={p.url} target="_blank" rel="noreferrer noopener" className="text-primary hover:underline">{t('social.openPost')} ↗</a>}
        <span className="ms-auto flex items-center gap-1.5">
          {p.importedVersionId ? <Badge tone="success"><Icon name="check" size={11} />{t('social.imported')}</Badge> : (
            <>
              <select value={role} onChange={(e) => setRole(e.target.value)} aria-label={t('social.role')} className="rounded-sm border border-line bg-surface px-1.5 py-0.5 text-[11px]">
                {['claim_source', 'candidate_evidence', 'reaction'].map((r) => <option key={r} value={r}>{t(`social.roleName.${r}`)}</option>)}
              </select>
              <Button variant="secondary" disabled={imp.isPending} onClick={() => imp.mutate({ postId: p.id, role })}>{imp.isPending ? <Spinner /> : <Icon name="plus" size={12} />}{t('social.import')}</Button>
            </>
          )}
        </span>
      </div>
    </Card>
  )
}
