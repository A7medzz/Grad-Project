// F06 — same-event coverage comparison. Every observation is bound to an exact passage; omission means
// "absent from the selected texts", and emphasis is described, never judged.
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError, usingMock } from '../../api/client'
import { useComparison, useComparisons, useDocuments, useNoteComparison, useSearch, useStartComparison } from '../../api/hooks'
import type { AlignedGroup, ComparedArticle, ComparedFact, ComparisonRun, EventDecision, EventStatus } from '../../api/types'
import { Badge, Button, Card, Spinner, type Tone } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'
import { dirFor, formatDate, formatDateTime } from '../../lib/format'
import { plainValue } from '../factchecks/relations'

const EVENT_TONE: Record<EventStatus, Tone> = { same_event: 'success', uncertain: 'warning', different_event: 'danger', too_little_text: 'neutral' }

interface Picked { versionId: string; title: string; outlet: string; language: string; publishedAt: string | null; source: 'investigation' | 'corpus' }

export function ComparePage() {
  const { t, i18n } = useTranslation()
  const lng = i18n.resolvedLanguage ?? 'en'
  const { investigationId = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const { data: runs = [] } = useComparisons(investigationId)
  const runId = params.get('run') ?? runs[0]?.id
  const { data: run } = useComparison(investigationId, runId)

  return (
    <div className="flex gap-6">
      <div className="flex w-105 shrink-0 flex-col gap-4">
        {usingMock && <p className="rounded-md bg-warning-soft p-3 text-xs text-warning">{t('claims.needsBackend')}</p>}
        <SetupCard investigationId={investigationId} onStarted={(id) => setParams({ run: id }, { replace: true })} />
        {runs.length > 0 && (
          <Card className="flex flex-col gap-1.5 p-4">
            <h3 className="text-xs font-semibold">{t('compare.history')}</h3>
            {runs.map((r) => (
              <button key={r.id} type="button" onClick={() => setParams({ run: r.id }, { replace: true })}
                className={`flex flex-col rounded-sm px-2.5 py-2 text-start text-xs ${r.id === runId ? 'bg-primary-soft' : 'hover:bg-surface-muted'}`}>
                <span className="line-clamp-1 font-medium" dir="auto">{r.event}</span>
                <span className="text-ink-muted">{t('compare.nArticles', { count: r.versionIds.length })} · {formatDateTime(r.createdAt, lng)} · {r.outcome ? t(`compare.outcome.${r.outcome}`) : t(`compare.state.${r.state}`)}</span>
              </button>
            ))}
          </Card>
        )}
        <div className="flex gap-2.5 rounded-md bg-primary-soft p-3.5 text-xs leading-relaxed text-primary">
          <Icon name="info" className="mt-0.5" /><p>{t('compare.notice')}</p>
        </div>
      </div>
      <section className="flex min-w-0 flex-1 flex-col gap-4" aria-live="polite">
        {!run && <Card className="border-dashed p-6 text-[13px] text-ink-muted">{t('compare.idle')}</Card>}
        {run && (run.state === 'queued' || run.state === 'running') && (
          <Card className="flex items-center gap-3 p-4 text-xs">
            <Spinner /><span>{t(run.messageKey ?? 'compare.msg.queued')}</span>
            <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-muted"><span className="block h-full bg-primary transition-all" style={{ width: `${run.progress}%` }} /></span>
          </Card>
        )}
        {run?.state === 'failed' && <p role="alert" className="rounded-md bg-danger-soft p-3 text-xs text-danger">{t(run.messageKey ?? 'compare.msg.error')}</p>}
        {run?.state === 'succeeded' && <Result key={run.id} run={run} investigationId={investigationId} lng={lng}
          onRerun={(id) => setParams({ run: id }, { replace: true })} />}
      </section>
    </div>
  )
}

function SetupCard({ investigationId, onStarted }: { investigationId: string; onStarted: (id: string) => void }) {
  const { t } = useTranslation()
  const { data: docs = [] } = useDocuments(investigationId)
  const search = useSearch(investigationId)
  const start = useStartComparison(investigationId)
  const [event, setEvent] = useState('')
  const [ws, setWs] = useState('')
  const [we, setWe] = useState('')
  const [picked, setPicked] = useState<Picked[]>([])
  const [query, setQuery] = useState('')
  const has = (id: string) => picked.some((p) => p.versionId === id)
  const toggle = (p: Picked) => setPicked((xs) => (has(p.versionId) ? xs.filter((x) => x.versionId !== p.versionId) : xs.length >= 6 ? xs : [...xs, p]))
  const err = start.error instanceof ApiError ? start.error.code : null

  return (
    <Card className="flex flex-col gap-3 p-5">
      <h2 className="text-sm font-semibold">{t('compare.setup')}</h2>
      <label className="flex flex-col gap-1.5">
        <span className="text-[11px] font-medium tracking-wide text-ink-muted uppercase">{t('compare.event')}</span>
        <textarea value={event} onChange={(e) => setEvent(e.target.value)} rows={2} dir="auto" placeholder={t('compare.eventPlaceholder')}
          className="rounded-sm border border-line p-2.5 text-[13px] focus:border-primary focus:outline-none" />
      </label>
      <div className="flex gap-2 text-xs">
        <label className="flex flex-1 flex-col gap-1"><span className="text-ink-muted">{t('compare.from')}</span>
          <input type="date" value={ws} onChange={(e) => setWs(e.target.value)} className="rounded-sm border border-line px-2 py-1" /></label>
        <label className="flex flex-1 flex-col gap-1"><span className="text-ink-muted">{t('compare.to')}</span>
          <input type="date" value={we} onChange={(e) => setWe(e.target.value)} className="rounded-sm border border-line px-2 py-1" /></label>
      </div>

      <div className="flex flex-col gap-1.5">
        <p className="text-[11px] font-medium tracking-wide text-ink-muted uppercase">{t('compare.articles')} ({picked.length}/6)</p>
        {picked.length > 0 && (
          <ol className="flex flex-col gap-1">
            {picked.map((p, i) => (
              <li key={p.versionId} className="flex items-center gap-2 rounded-sm bg-surface-muted px-2.5 py-1.5 text-xs">
                <span className="font-mono font-semibold text-primary">A{i + 1}</span>
                <span className="min-w-0 flex-1 truncate" dir="auto">{p.title}</span>
                <span className="shrink-0 text-ink-muted">{p.outlet}</span>
                <button type="button" aria-label={t('common.remove')} onClick={() => toggle(p)} className="rounded p-0.5 text-ink-muted hover:bg-surface"><Icon name="x" size={12} /></button>
              </li>
            ))}
          </ol>
        )}
        <details className="rounded-sm border border-line p-2.5 text-xs" open={picked.length < 2}>
          <summary className="cursor-pointer font-medium">{t('compare.fromInvestigation', { count: docs.length })}</summary>
          <ul className="mt-2 flex max-h-52 flex-col gap-1 overflow-y-auto">
            {docs.length === 0 && <li className="text-ink-muted">{t('compare.noDocs')}</li>}
            {docs.map((d) => (
              <li key={d.id}>
                <label className="flex items-center gap-2 rounded px-1 py-0.5 hover:bg-surface-muted">
                  <input type="checkbox" checked={has(d.id)} onChange={() => toggle({ versionId: d.id, title: d.title, outlet: d.outlet, language: d.language, publishedAt: d.publishedAt, source: 'investigation' })} />
                  <span className="min-w-0 flex-1 truncate" dir="auto">{d.title}</span>
                  {d.dataset?.startsWith('social:') && <Badge tone="primary">{t('compare.post')}</Badge>}
                  <span className="shrink-0 text-ink-muted">{d.language.toUpperCase()}</span>
                </label>
              </li>
            ))}
          </ul>
        </details>
        <details className="rounded-sm border border-line p-2.5 text-xs">
          <summary className="cursor-pointer font-medium">{t('compare.fromCorpus')}</summary>
          <form className="mt-2 flex gap-1.5" onSubmit={(e) => { e.preventDefault(); if (query.trim()) search.mutate({ query, filters: { languages: ['ar', 'en'], includeUnknownDates: true, scope: 'all' } }) }}>
            <input value={query} onChange={(e) => setQuery(e.target.value)} dir="auto" placeholder={t('compare.searchPlaceholder')} className="flex-1 rounded-sm border border-line px-2 py-1" />
            <Button type="submit" variant="secondary" disabled={search.isPending}>{search.isPending ? <Spinner /> : <Icon name="search" size={13} />}</Button>
          </form>
          <ul className="mt-2 flex max-h-60 flex-col gap-1 overflow-y-auto">
            {search.data?.results.map((r) => (
              <li key={r.document.id}>
                <label className="flex items-start gap-2 rounded px-1 py-1 hover:bg-surface-muted">
                  <input type="checkbox" className="mt-0.5" checked={has(r.document.id)}
                    onChange={() => toggle({ versionId: r.document.id, title: r.document.title, outlet: r.document.outlet, language: r.document.language, publishedAt: r.document.publishedAt, source: 'corpus' })} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium" dir="auto">{r.document.title}</span>
                    <span className="text-ink-muted">{r.document.outlet} · {r.document.language.toUpperCase()}{r.document.dataset ? ` · ${r.document.dataset}` : ''}</span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </details>
        <Link to={`../social?purpose=coverage&text=${encodeURIComponent(event)}`} className="self-start text-xs text-primary hover:underline">
          {t('compare.findPosts')} →
        </Link>
      </div>
      {err && <p role="alert" className="text-xs text-danger">{t(`compare.err.${err}`, { defaultValue: t('common.error') })}</p>}
      <Button disabled={!event.trim() || picked.length < 2 || start.isPending || usingMock}
        onClick={() => start.mutate({ event, versionIds: picked.map((p) => p.versionId), windowStart: ws || null, windowEnd: we || null }, { onSuccess: (r) => onStarted(r.id) })}>
        {start.isPending && <Spinner />}{t('compare.run')}
      </Button>
      {picked.length < 2 && <p className="text-[11px] text-ink-muted">{t('compare.needTwo')}</p>}
    </Card>
  )
}

const isUsed = (a: ComparedArticle) => a.eventCheck.used ?? (a.eventCheck.status === 'same_event' || a.eventCheck.status === 'uncertain')

function Result({ run, investigationId, lng, onRerun }: { run: ComparisonRun; investigationId: string; lng: string; onRerun: (id: string) => void }) {
  const { t } = useTranslation()
  const r = run.result
  const articles = r.articles ?? []
  const facts = Object.fromEntries((r.facts ?? []).map((f) => [f.id, f])) as Record<string, ComparedFact>
  const usable = articles.filter(isUsed)
  // The user's same-event decisions: start from this run's, rerun as a new linked run (results are never edited).
  const [decisions, setDecisions] = useState<Record<string, EventDecision>>(run.eventDecisions ?? {})
  const changed = JSON.stringify(Object.entries(decisions).sort()) !== JSON.stringify(Object.entries(run.eventDecisions ?? {}).sort())
  const rerun = useStartComparison(investigationId)
  const needsDecision = articles.filter((a) => a.eventCheck.status === 'uncertain' && !a.eventCheck.userDecision).length
  const decide = (versionId: string, v: string) => setDecisions((d) => {
    const next = { ...d }
    if (v === 'auto') delete next[versionId]
    else next[versionId] = v as EventDecision
    return next
  })
  const aligned = r.aligned ?? []
  const [only, setOnly] = useState<'all' | 'differs' | 'agrees'>('all')
  const shown = aligned.filter((g) => only === 'all' || g.status === only)
  const label = (i: number) => articles[i]?.label ?? `A${i + 1}`

  return (
    <>
      {run.stale && <p className="rounded-md bg-warning-soft p-3 text-xs text-warning">{t('compare.stale')}</p>}
      <Card className="flex flex-col gap-3 p-5">
        <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
          <Badge tone="ai"><Icon name="sparkle" size={12} />{t('compare.generated')}</Badge>
          <span>{t(`compare.method.${run.method}`, { model: run.model, defaultValue: run.method })}</span>
          <span className="ms-auto">{run.outcome && <Badge tone={run.outcome === 'ok' ? 'success' : 'warning'}>{t(`compare.outcome.${run.outcome}`)}</Badge>}</span>
        </div>
        <p className="source-text text-[15px] font-semibold" dir="auto">{run.event}</p>
        {(run.windowStart || run.windowEnd) && <p className="text-xs text-ink-muted" dir="ltr">{run.windowStart ?? '…'} → {run.windowEnd ?? '…'}</p>}
        <div className="grid grid-cols-3 gap-2">
          <Stat tone="success" value={r.counts?.agree ?? 0} label={t('compare.stat.agree')} />
          <Stat tone="danger" value={r.counts?.differ ?? 0} label={t('compare.stat.differ')} />
          <Stat tone="primary" value={r.counts?.singleSource ?? 0} label={t('compare.stat.single')} />
        </div>
        {(r.summary ?? []).length > 0 && (
          <ul className="flex flex-col gap-1.5 border-s-2 border-ai/40 ps-3">
            {r.summary!.map((s, i) => (
              <li key={i} className="text-[13px]" dir="auto">{s.text}{' '}
                {s.citations.map((c) => <a key={c} href={`#${c}`} className="me-1 rounded bg-ai-soft px-1 font-mono text-[10px] text-ai hover:underline">{c}</a>)}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
          <h3 className="text-sm font-semibold">{t('compare.eventCheck')}</h3>
          {needsDecision > 0 && <Badge tone="warning">{t('compare.decide.needed', { count: needsDecision })}</Badge>}
          {changed && (
            <Button className="ms-auto" disabled={rerun.isPending}
              onClick={() => rerun.mutate({ event: run.event, versionIds: run.versionIds, windowStart: run.windowStart, windowEnd: run.windowEnd,
                eventDecisions: decisions, basedOn: run.id }, { onSuccess: (n) => onRerun(n.id) })}>
              {rerun.isPending ? <Spinner /> : <Icon name="history" size={14} />}{t('compare.decide.rerun')}
            </Button>
          )}
        </div>
        <p className="border-b border-line px-4 py-2 text-xs text-ink-muted">{t('compare.decide.hint')}</p>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-surface-muted text-ink-muted">
              <tr>{['article', 'source', 'date', 'event', 'window', 'entities', 'decision'].map((h) => <th key={h} scope="col" className="px-3 py-2 text-start font-medium">{t(`compare.col.${h}`)}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-line">
              {articles.map((a) => <ArticleRow key={a.versionId} a={a} lng={lng} decision={decisions[a.versionId] ?? 'auto'} onDecide={(v) => decide(a.versionId, v)} />)}
            </tbody>
          </table>
        </div>
        {run.basedOn && <p className="border-t border-line px-4 py-2 text-xs text-ink-muted">{t('compare.decide.basedOn')}</p>}
      </Card>

      <Card className="flex flex-col gap-3 p-5">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold">{t('compare.aligned')}</h3>
          <span className="text-xs text-ink-muted">{t('compare.alignedHint')}</span>
          <span className="ms-auto flex gap-1">
            {(['all', 'differs', 'agrees'] as const).map((k) => (
              <button key={k} type="button" aria-pressed={only === k} onClick={() => setOnly(k)}
                className={`rounded-full border px-2.5 py-0.5 text-xs ${only === k ? 'border-primary bg-primary text-white' : 'border-line text-ink-muted hover:text-ink'}`}>{t(`compare.filter.${k}`)}</button>
            ))}
          </span>
        </div>
        {shown.length === 0 && <p className="text-xs text-ink-muted">{t('compare.noneAligned')}</p>}
        {shown.length > 0 && (
          <div className="overflow-x-auto rounded-sm border border-line">
            <table className="w-full table-fixed text-xs">
              <thead className="bg-surface-muted text-ink-muted">
                <tr>
                  <th scope="col" className="w-28 px-3 py-2 text-start font-medium">{t('compare.col.result')}</th>
                  {usable.map((a) => <th key={a.index} scope="col" className="px-3 py-2 text-start font-medium"><span className="font-mono text-primary">{a.label}</span> <bdi className="font-normal">{a.outlet}</bdi></th>)}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {shown.map((g) => <GroupRow key={g.id} g={g} usable={usable} facts={facts} label={label} />)}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="flex flex-col gap-3 p-5">
        <h3 className="text-sm font-semibold">{t('compare.single')}</h3>
        <p className="text-xs text-ink-muted">{t('compare.singleHint')}</p>
        <div className="grid gap-3 lg:grid-cols-2">
          {usable.map((a) => {
            const items = (r.singleSource ?? []).filter((s) => s.article === a.index)
            const emph = r.emphasis?.find((e) => e.article === a.index)
            return (
              <div key={a.index} className="flex flex-col gap-1.5 rounded-sm border border-line p-3">
                <p className="text-xs font-semibold"><span className="font-mono text-primary">{a.label}</span> <bdi>{a.outlet}</bdi> <span className="font-normal text-ink-muted">· {t('compare.onlyHere', { count: items.length })}</span></p>
                {emph && <p className="text-[11px] text-ink-muted">{t('compare.emphasis', { lead: emph.leadOnlyHere, shared: emph.leadShared, attributed: emph.attributed, numbers: emph.numbers })}</p>}
                <ul className="flex flex-col gap-1">
                  {items.slice(0, 8).map((s) => {
                    const f = facts[s.fact]
                    return (
                      <li key={s.id} id={s.id} className="flex gap-1.5 text-xs">
                        <span className="shrink-0 font-mono text-[10px] text-ink-muted">{s.id}</span>
                        <span className="source-text" dir={dirFor(f.language)}>{f.text}</span>
                        {s.lead && <Badge tone="primary" className="shrink-0">{t('compare.lead')}</Badge>}
                      </li>
                    )
                  })}
                  {items.length === 0 && <li className="text-xs text-ink-muted">{t('compare.nothingOnly')}</li>}
                </ul>
              </div>
            )
          })}
        </div>
      </Card>

      {(r.limitations ?? []).length > 0 && (
        <Card className="flex flex-col gap-1.5 p-5">
          <h3 className="text-sm font-semibold">{t('compare.limitations')}</h3>
          <ul className="flex flex-col gap-1">
            {r.limitations!.map((l) => <li key={l} className="flex items-start gap-2 text-xs"><Icon name="info" size={13} className="mt-px text-warning" />{t(`compare.limit.${l}`)}</li>)}
          </ul>
        </Card>
      )}
      <ReviewNote run={run} investigationId={investigationId} lng={lng} />
    </>
  )
}

function Stat({ tone, value, label }: { tone: Tone; value: number; label: string }) {
  const ink = tone === 'success' ? 'text-success' : tone === 'danger' ? 'text-danger' : 'text-primary'
  return <div className="rounded-md border border-line p-3"><p className={`text-2xl font-semibold ${ink}`}>{value}</p><p className="text-xs">{label}</p></div>
}

function ArticleRow({ a, lng, decision, onDecide }: { a: ComparedArticle; lng: string; decision: string; onDecide: (v: string) => void }) {
  const { t } = useTranslation()
  const c = a.eventCheck
  return (
    <tr className={!isUsed(a) ? 'bg-danger-soft/40' : ''}>
      <td className="px-3 py-2"><span className="me-1.5 font-mono font-semibold text-primary">{a.label}</span><span dir="auto">{a.title}</span></td>
      <td className="px-3 py-2"><bdi>{a.outlet}</bdi>{a.dataset?.startsWith('social:') && <Badge tone="primary" className="ms-1">{t('compare.post')}</Badge>}<span className="ms-1 text-ink-muted">{a.language.toUpperCase()}</span></td>
      <td className="px-3 py-2">{a.publishedAt ? formatDate(a.publishedAt, lng) : <span className="text-ink-muted">{t('search.dateUnknown')}</span>}</td>
      <td className="px-3 py-2"><Badge tone={EVENT_TONE[c.status]}>{t(`compare.ev.${c.status}`)}</Badge>{c.similarity != null && <span className="ms-1 font-mono text-[10px] text-ink-muted" dir="ltr">{Math.round(c.similarity * 100)}%</span>}</td>
      <td className="px-3 py-2">{t(`compare.win.${c.window}`)}</td>
      <td className="px-3 py-2 text-ink-muted">{c.sharedEntities.length ? c.sharedEntities.join(', ') : '—'}</td>
      <td className="px-3 py-2">
        <select aria-label={t('compare.col.decision')} value={decision} disabled={c.status === 'too_little_text'} onChange={(e) => onDecide(e.target.value)}
          className="rounded-sm border border-line bg-surface px-1.5 py-1 text-xs">
          <option value="auto">{t('compare.decide.auto')}</option>
          <option value="include">{t('compare.decide.include')}</option>
          <option value="exclude">{t('compare.decide.exclude')}</option>
        </select>
        <span className="ms-1.5 text-ink-muted">{isUsed(a) ? t('compare.decide.used') : t('compare.decide.notUsed')}</span>
      </td>
    </tr>
  )
}

function GroupRow({ g, usable, facts, label }: { g: AlignedGroup; usable: ComparedArticle[]; facts: Record<string, ComparedFact>; label: (i: number) => string }) {
  const { t } = useTranslation()
  const byDoc = Object.fromEntries(g.facts.map((id) => [facts[id]?.doc, facts[id]]))
  return (
    <tr id={g.id} className={g.status === 'differs' ? 'bg-danger-soft/30' : ''}>
      <td className="px-3 py-2 align-top">
        <span className="block font-mono text-[10px] text-ink-muted">{g.id}</span>
        {g.status === 'agrees'
          ? <span className="inline-flex items-center gap-1 font-medium text-success"><Icon name="check" size={13} />{t('compare.agrees')}</span>
          : <span className="inline-flex items-center gap-1 font-medium text-danger"><Icon name="x" size={13} />{t('compare.differs')}</span>}
        {g.differences.map((d, i) => (
          <span key={i} className="mt-1 block text-[11px] text-danger">{t(`pm.slot.${d.slot}`)}: {label(facts[d.a]?.doc)} <bdi>{plainValue(d.slot, d.aValue, t)}</bdi> ≠ {label(facts[d.b]?.doc)} <bdi>{plainValue(d.slot, d.bValue, t)}</bdi></span>
        ))}
        {g.timing === 'different_days' && <span className="mt-1 block text-[11px] text-warning">{t('compare.maybeUpdate')}</span>}
      </td>
      {usable.map((a) => {
        const f = byDoc[a.index]
        return (
          <td key={a.index} className="px-3 py-2 align-top">
            {f ? <span className="source-text" dir={dirFor(f.language)}>{f.text}</span> : <span className="italic text-ink-muted">{t('compare.notInArticle')}</span>}
          </td>
        )
      })}
    </tr>
  )
}

function ReviewNote({ run, investigationId, lng }: { run: ComparisonRun; investigationId: string; lng: string }) {
  const { t } = useTranslation()
  const save = useNoteComparison(investigationId, run.id)
  const [note, setNote] = useState(run.note)
  return (
    <Card className="flex flex-col gap-2 p-5">
      <div className="flex items-center gap-2"><Badge tone="human">{t('assess.human')}</Badge><h3 className="text-sm font-semibold">{t('compare.review')}</h3>
        {run.reviewedAt && <span className="ms-auto text-xs text-ink-muted">{t('compare.reviewedAt', { when: formatDateTime(run.reviewedAt, lng) })}</span>}</div>
      <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} dir="auto" placeholder={t('compare.notePlaceholder')}
        className="rounded-sm border border-line p-2.5 text-[13px] focus:border-primary focus:outline-none" />
      <div className="flex gap-2">
        <Button variant="secondary" className="ms-auto" disabled={save.isPending} onClick={() => save.mutate({ note, reviewed: false })}>{t('compare.saveNote')}</Button>
        <Button disabled={save.isPending} onClick={() => save.mutate({ note, reviewed: true })}><Icon name="check" size={13} />{t('compare.markReviewed')}</Button>
      </div>
    </Card>
  )
}
