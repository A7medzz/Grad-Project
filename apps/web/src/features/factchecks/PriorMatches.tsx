// Previous-check results, written for a reader who has not seen the matching rules.
//
// 1. One answer sentence first ("Yes — checked before" / "Not this exact claim" / "Nothing found").
// 2. Results grouped by what the user may do with them: same claim → details changed → same topic → loose.
// 3. Each card says in words why it landed in its group, then shows only the details that carry
//    information (a row of "—" vs "—" or "no" vs "no" is hidden, not shown as a green "Matches").
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { TFunction } from 'i18next'
import type { FactCheckMatch, MatchRelation, SlotComparison } from '../../api/types'
import { Badge, Card, type Tone } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'
import { formatDate } from '../../lib/format'
import { RELATIONS, VERDICT_TONE, plainValue, relationOf } from './relations'

const REL_TONE: Record<MatchRelation, Tone> = {
  same_claim: 'success',
  different_details: 'danger',
  same_topic: 'primary',
  loosely_related: 'neutral',
}

// ------------------------------------------------------------------ answer banner
export function PriorAnswer({ matches, lng }: { matches: FactCheckMatch[]; lng: string }) {
  const { t } = useTranslation()
  const by = groupBy(matches)
  const first = by.same_claim[0]?.factCheck
  let tone: 'success' | 'warning' | 'neutral' = 'neutral'
  let title: string
  let body: string
  if (by.same_claim.length) {
    tone = 'success'
    title = t('pm.answer.yes')
    body = first.verdictOriginal
      ? t('pm.answer.yesBody', { publisher: first.publisher || t('viewer.unknown'), verdict: first.verdictOriginal, date: when(first, lng, t) })
      : t('pm.answer.yesNoVerdict', { publisher: first.publisher || t('viewer.unknown') })
    if (by.same_claim.length > 1) body += ' ' + t('pm.answer.moreSame', { count: by.same_claim.length - 1 })
  } else if (by.different_details.length) {
    tone = 'warning'
    title = t('pm.answer.similar')
    body = t('pm.answer.similarBody', { count: by.different_details.length })
  } else if (by.same_topic.length) {
    title = t('pm.answer.topic')
    body = t('pm.answer.topicBody', { count: by.same_topic.length })
  } else if (by.loosely_related.length) {
    title = t('pm.answer.none')
    body = t('pm.answer.looseBody', { count: by.loosely_related.length })
  } else {
    title = t('pm.answer.none')
    body = t('prior.emptyHint')
  }
  const cls = tone === 'success' ? 'border-success/30 bg-success-soft' : tone === 'warning' ? 'border-warning/30 bg-warning-soft' : 'border-line bg-surface'
  const ink = tone === 'success' ? 'text-success' : tone === 'warning' ? 'text-warning' : 'text-ink'
  return (
    <div className={`flex gap-3 rounded-lg border p-4 ${cls}`} role="status">
      <Icon name={tone === 'success' ? 'check' : 'info'} size={20} className={`mt-0.5 ${ink}`} />
      <div className="flex flex-col gap-1">
        <p className={`text-[15px] font-semibold ${ink}`}>{title}</p>
        <p className="text-[13px] text-ink" dir="auto">{body}</p>
        {matches.length > 0 && <p className="text-xs text-ink-muted">{t('pm.answer.caution')}</p>}
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ grouped list
export function PriorMatchList({ matches, lng }: { matches: FactCheckMatch[]; lng: string }) {
  const { t } = useTranslation()
  const [filter, setFilter] = useState<MatchRelation | 'all'>('all')
  const [showLoose, setShowLoose] = useState(false)
  const by = groupBy(matches)
  const visible = RELATIONS.filter((r) => (filter === 'all' || filter === r) && by[r].length)

  return (
    <div className="flex flex-col gap-4">
      <PriorAnswer matches={matches} lng={lng} />
      {matches.length > 0 && (
        <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={t('prior.filterLabel')}>
          {(['all', ...RELATIONS] as const).map((r) => {
            const n = r === 'all' ? matches.length : by[r].length
            if (r !== 'all' && !n) return null
            const active = filter === r
            return (
              <button key={r} type="button" role="radio" aria-checked={active} onClick={() => setFilter(r)}
                className={`rounded-full border px-3 py-1 text-xs font-medium ${active ? 'border-primary bg-primary text-white' : 'border-line bg-surface text-ink-muted hover:text-ink'}`}>
                {r === 'all' ? t('prior.filter.all') : t(`pm.rel.${r}.short`)} <span className="opacity-70">({n})</span>
              </button>
            )
          })}
        </div>
      )}
      {visible.map((r) => {
        const items = by[r]
        const collapsed = r === 'loosely_related' && filter !== r && !showLoose
        return (
          <section key={r} className="flex flex-col gap-2.5" aria-label={t(`pm.rel.${r}.title`)}>
            <header className="flex flex-col gap-0.5">
              <h3 className="flex items-center gap-2 text-sm font-semibold">
                <Badge tone={REL_TONE[r]}>{items.length}</Badge>{t(`pm.rel.${r}.title`)}
              </h3>
              <p className="text-xs text-ink-muted">{t(`pm.rel.${r}.explain`)}</p>
            </header>
            {collapsed ? (
              <button type="button" onClick={() => setShowLoose(true)}
                className="self-start rounded-sm border border-dashed border-line px-3 py-2 text-xs text-ink-muted hover:text-ink">
                {t('pm.showLoose', { count: items.length })}
              </button>
            ) : items.map((m) => <MatchCard key={m.factCheck.id} match={m} lng={lng} />)}
          </section>
        )
      })}
    </div>
  )
}

function groupBy(matches: FactCheckMatch[]): Record<MatchRelation, FactCheckMatch[]> {
  const out: Record<MatchRelation, FactCheckMatch[]> = { same_claim: [], different_details: [], same_topic: [], loosely_related: [] }
  for (const m of matches) out[relationOf(m)].push(m)
  return out
}

function when(f: FactCheckMatch['factCheck'], lng: string, t: TFunction) {
  if (f.publishedAt) return formatDate(f.publishedAt, lng)
  if (f.claimDate) return t('prior.claimDate', { date: formatDate(f.claimDate, lng) })
  return t('search.dateUnknown')
}

// ------------------------------------------------------------------ one result
const EMPTY = '—'

/** Rows worth showing: a value on at least one side, or a non-default negation/hedge. */
function informativeRows(cmp: SlotComparison[]) {
  return cmp.filter((c) => {
    if (c.slot === 'negation') return c.ours === 'yes' || c.theirs === 'yes'
    if (c.slot === 'modality') return c.status === 'differs' || c.ours === 'hedged' || c.theirs === 'hedged'
    return c.ours !== EMPTY || c.theirs !== EMPTY
  })
}

export function MatchCard({ match, lng }: { match: FactCheckMatch; lng: string }) {
  const { t } = useTranslation()
  const f = match.factCheck
  const rel = relationOf(match)
  const rows = informativeRows(match.comparison)
  const differs = match.comparison.filter((c) => c.status === 'differs')
  const [open, setOpen] = useState(rel !== 'loosely_related')

  const value = (slot: string, v: string) => {
    if (v === EMPTY) return <span className="italic text-ink-muted">{t('pm.notMentioned')}</span>
    if (slot === 'negation') return v === 'yes' ? t('pm.val.negYes') : t('pm.val.negNo')
    if (slot === 'modality') return t(`pm.val.mod.${v}`)
    if (slot === 'date' && v.startsWith('--')) return <bdi dir="ltr">{v.slice(2).split('-').reverse().join('/')} <span className="text-ink-muted">({t('pm.noYear')})</span></bdi>
    if (slot === 'date') return <bdi dir="ltr">{v}</bdi>
    return <bdi>{v}</bdi>
  }
  const verdict = (c: SlotComparison) => {
    if (c.status === 'match') return <span className="inline-flex items-center gap-1 font-medium text-success"><Icon name="check" size={13} />{t('pm.res.same')}</span>
    if (c.status === 'differs') return <span className="inline-flex items-center gap-1 font-medium text-danger"><Icon name="x" size={13} />{t('pm.res.different')}</span>
    return <span className="text-ink-muted">{t('pm.res.cantCompare')}</span>
  }
  const pct = match.similarity != null ? Math.max(0, Math.round(match.similarity * 100)) : null
  const closeness = pct == null ? null : pct >= 85 ? 'very' : pct >= 65 ? 'close' : pct >= 50 ? 'some' : 'low'
  const diffText = differs.map((c) => t('pm.diffItem', { slot: t(`pm.slot.${c.slot}`), ours: plainValue(c.slot, c.ours, t), theirs: plainValue(c.slot, c.theirs, t) }))

  return (
    <Card className={`flex flex-col gap-3 p-4.5 ${rel === 'same_claim' ? 'border-success/40' : rel === 'different_details' ? 'border-danger/30' : ''}`}>
      <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
        <Badge tone={REL_TONE[rel]}>{t(`pm.rel.${rel}.short`)}</Badge>
        <span><bdi className="font-medium text-ink">{f.publisher || t('viewer.unknown')}</bdi> · {when(f, lng, t)}</span>
        {f.dataset && <span className="ms-auto font-mono text-[10px]">{f.dataset}</span>}
      </div>

      <div>
        <p className="mb-1 text-[11px] font-medium tracking-wide text-ink-muted uppercase">{t('pm.checkedClaim')}</p>
        <p className="source-text text-[15px] font-medium" dir={f.language === 'ar' ? 'rtl' : 'ltr'}>{f.claim}</p>
        {f.claimEn && f.claimEn !== f.claim && (
          <p className="mt-1 text-xs text-ink-muted" dir="ltr"><span className="font-medium">{t('prior.translation')}</span> {f.claimEn}</p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md bg-surface-muted px-3 py-2.5 text-xs">
        <span className="flex items-center gap-2">
          <span className="text-ink-muted">{t('pm.theirVerdict')}</span>
          {f.verdictOriginal
            ? <Badge tone={f.verdictLabel ? VERDICT_TONE[f.verdictLabel] : 'neutral'} className="text-[13px]"><bdi>{f.verdictOriginal}</bdi></Badge>
            : <span className="italic text-ink-muted">{t('prior.noVerdict')}</span>}
        </span>
        {pct != null && (
          <span className="flex items-center gap-2" title={t('pm.closenessTip')}>
            <span className="text-ink-muted">{t('pm.closeness')}</span>
            <span className="h-1.5 w-20 overflow-hidden rounded-full bg-line" aria-hidden="true">
              <span className={`block h-full ${pct >= 65 ? 'bg-success' : pct >= 50 ? 'bg-primary' : 'bg-ink-muted'}`} style={{ width: `${Math.min(100, pct)}%` }} />
            </span>
            <span className="font-medium">{t(`pm.close.${closeness}`)}</span>
            <span className="font-mono text-[10px] text-ink-muted" dir="ltr">{pct}%</span>
          </span>
        )}
      </div>

      <p className={`flex items-start gap-2 rounded-sm p-2.5 text-xs ${rel === 'same_claim' ? 'bg-success-soft text-success' : rel === 'different_details' ? 'bg-danger-soft text-danger' : 'bg-primary-soft text-primary'}`}>
        <Icon name="info" size={14} className="mt-px" />
        <span>
          {rel === 'different_details'
            ? t('pm.why.different_details', { diffs: diffText.join(lng === 'ar' ? '، ' : '; ') })
            : t(`pm.why.${rel}`)}
        </span>
      </p>

      {rel === 'loosely_related' && (
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="self-start text-xs text-primary hover:underline">
          {open ? t('pm.hideDetails') : t('pm.showDetails')}
        </button>
      )}
      {open && (
        rows.length ? (
          <div className="overflow-hidden rounded-sm border border-line">
            <table className="w-full text-xs">
              <caption className="sr-only">{t('pm.tableCaption')}</caption>
              <thead className="bg-surface-muted text-ink-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 text-start font-medium">{t('pm.col.detail')}</th>
                  <th scope="col" className="px-3 py-2 text-start font-medium">{t('pm.col.yours')}</th>
                  <th scope="col" className="px-3 py-2 text-start font-medium">{t('pm.col.theirs')}</th>
                  <th scope="col" className="px-3 py-2 text-start font-medium">{t('pm.col.result')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((c) => (
                  <tr key={c.slot} className={c.status === 'differs' ? 'bg-danger-soft/50' : ''}>
                    <th scope="row" className="px-3 py-2 text-start font-medium">{t(`pm.slot.${c.slot}`)}</th>
                    <td className="px-3 py-2 text-start">{value(c.slot, c.ours)}</td>
                    <td className="px-3 py-2 text-start">{value(c.slot, c.theirs)}</td>
                    <td className="px-3 py-2">{verdict(c)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {rows.some((c) => c.status === 'unknown') && <p className="border-t border-line bg-surface-muted/50 px-3 py-1.5 text-[11px] text-ink-muted">{t('pm.cantCompareHint')}</p>}
          </div>
        ) : (
          <p className="text-xs text-ink-muted">{t('pm.noDetails')}</p>
        )
      )}

      {f.url && (
        <div className="flex justify-end">
          <a href={f.url} target="_blank" rel="noreferrer noopener" className="rounded-sm px-3.5 py-2 text-[13px] font-medium text-primary hover:bg-primary-soft">
            {t('pm.openArticle')} ↗
          </a>
        </div>
      )}
    </Card>
  )
}
