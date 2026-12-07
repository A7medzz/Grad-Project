import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router-dom'
import { api, usingMock } from '../../api/client'
import { useCreateClaim, useDetectedSlots, useFactCheckSearch, useFactCheckSearchOverrides } from '../../api/hooks'
import type { ContextSlots, FactCheckMatch, SlotOverrides } from '../../api/types'
import { Badge, Button, Card, Segmented, Spinner } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'
import { formatDate } from '../../lib/format'

type Filter = 'all' | 'same_claim' | 'related_different'
const SLOT_KEYS = ['date', 'quantity', 'entity', 'negation', 'modality'] as const
// Claims from the loaded archives: an exact AraFacts claim, the same claim with a changed
// number (should become "related — different claim"), and an English AVeriTeC claim.
const CLAIM_EXAMPLES = [
  'الشركة المالكة للعبة ببجي أعلنت أن اللعبة ستُحذف بعد 24 ساعة بسبب دعوى قضائية من 36 دولة',
  'الشركة المالكة للعبة ببجي أعلنت أن اللعبة ستُحذف بعد 48 ساعة بسبب دعوى قضائية من 36 دولة',
  'Hunter Biden had no experience in Ukraine or in the energy sector when he joined the board of Burisma.',
]

function useDebounced<T>(value: T, ms = 350): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms)
    return () => clearTimeout(id)
  }, [value, ms])
  return v
}

export function PriorChecksPage() {
  const { t, i18n } = useTranslation()
  const lng = i18n.resolvedLanguage ?? 'en'
  const { investigationId = '' } = useParams()
  const navigate = useNavigate()
  const [claim, setClaim] = useState('')
  // Local preview while typing; the server's slots (gazetteer, scaled numbers) replace it once available.
  const preview = useMemo(() => api.extractSlots(claim), [claim])
  const debounced = useDebounced(claim)
  const server = useDetectedSlots(usingMock ? '' : debounced)
  const detected: ContextSlots = !usingMock && server.data && debounced === claim ? server.data : preview
  const [overrides, setOverrides] = useState<Partial<ContextSlots>>({})
  const slots: ContextSlots = { ...detected, ...overrides }
  const [editing, setEditing] = useState(false)
  const [filter, setFilter] = useState<Filter>('all')
  const legacy = useFactCheckSearch()
  const withOverrides = useFactCheckSearchOverrides()
  const find = usingMock ? legacy : withOverrides
  const search = () => usingMock
    ? legacy.mutate({ claim, slots })
    : withOverrides.mutate({ claim, overrides: overrides as SlotOverrides })
  const save = useCreateClaim(investigationId)

  const matches = (find.data ?? []).filter((m) => filter === 'all' || m.kind === filter)
  const slotValue = (k: (typeof SLOT_KEYS)[number]) => {
    const v = slots[k]
    if (k === 'negation') return v ? t('prior.yes') : t('prior.no')
    if (k === 'modality') return t(`prior.modality.${v}`)
    if (k === 'entity' && !overrides.entity && slots.entities?.length) return slots.entities.join(', ')
    return (v as string | null) ?? t('prior.none')
  }

  return (
    <div className="flex gap-6">
      <div className="flex w-105 shrink-0 flex-col gap-4">
        <Card className="flex flex-col gap-3.5 p-5">
          <label className="flex flex-col gap-2">
            <span className="text-[11px] font-medium tracking-wide text-ink-muted uppercase">{t('prior.claimLabel')}</span>
            <textarea
              value={claim}
              onChange={(e) => { setClaim(e.target.value); setOverrides({}) }}
              dir="auto"
              rows={3}
              placeholder={t('prior.claimPlaceholder')}
              className="source-text resize-y rounded-sm border border-line p-3 text-[17px] font-semibold focus:border-primary focus:outline-none"
            />
          </label>
          <div className="flex flex-wrap gap-1.5">
            <Badge tone="ai">{t('prior.autoSlots')}</Badge>
          </div>
          <hr className="border-line" />
          <p className="text-[11px] font-medium tracking-wide text-ink-muted uppercase">{t('prior.slots')}</p>
          <dl className="flex flex-col gap-2">
            {SLOT_KEYS.map((k) => (
              <div key={k} className="flex items-center gap-2">
                <dt className="text-[13px] text-ink-muted">{t(`prior.slot.${k}`)}</dt>
                <dd className="ms-auto">
                  {editing && (k === 'date' || k === 'quantity' || k === 'entity') ? (
                    <input
                      value={(slots[k] as string | null) ?? ''}
                      onChange={(e) => {
                        const v = e.target.value || null
                        // An edited quantity replaces the detected numbers it is compared against.
                        setOverrides((o) => ({ ...o, [k]: v, ...(k === 'quantity' ? { quantities: v ? [v] : [] } : {}) }))
                      }}
                      dir="ltr"
                      className="w-44 rounded-sm border border-line px-2 py-1 text-xs focus:border-primary focus:outline-none"
                    />
                  ) : editing && k === 'negation' ? (
                    <input type="checkbox" checked={slots.negation} onChange={(e) => setOverrides((o) => ({ ...o, negation: e.target.checked }))} aria-label={t('prior.slot.negation')} />
                  ) : (
                    <Badge tone={overrides[k] !== undefined ? 'human' : 'neutral'}>{slotValue(k)}</Badge>
                  )}
                </dd>
              </div>
            ))}
          </dl>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => setEditing((e) => !e)}>{editing ? t('prior.doneEditing') : t('prior.editSlots')}</Button>
            <Button className="ms-auto" disabled={find.isPending || !claim.trim()} onClick={search}>
              {find.isPending && <Spinner />}
              {t('prior.find')}
            </Button>
          </div>
          {!usingMock && (
            <Button variant="ghost" className="self-start" disabled={!claim.trim() || save.isPending}
              onClick={() => save.mutate({ text: claim }, { onSuccess: () => navigate(`/investigations/${investigationId}/claims`) })}>
              <Icon name="plus" size={14} />{t('prior.saveClaim')}
            </Button>
          )}
        </Card>
        <div className="flex gap-2.5 rounded-md bg-primary-soft p-3.5 text-xs leading-relaxed text-primary">
          <Icon name="info" className="mt-0.5" />
          <p>{t('prior.notice')}</p>
        </div>
      </div>

      <section className="flex min-w-0 flex-1 flex-col gap-3.5" aria-live="polite">
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 className="text-base font-semibold">{t('prior.title')}</h2>
          {find.data && <span className="text-[13px] text-ink-muted">{t('prior.count', { count: find.data.length })}</span>}
          <span className="ms-auto">
            <Segmented<Filter>
              label={t('prior.filterLabel')}
              value={filter}
              onChange={setFilter}
              options={[
                { value: 'all', label: t('prior.filter.all') },
                { value: 'same_claim', label: t('prior.filter.same') },
                { value: 'related_different', label: t('prior.filter.related') },
              ]}
            />
          </span>
        </div>

        {!find.data && !find.isPending && (
          <Card className="border-dashed p-6">
            <p className="text-[13px] text-ink-muted">{t('prior.idle')}</p>
            <p className="mt-4 text-xs font-medium text-ink-muted">{t('search.tryExamples')}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {CLAIM_EXAMPLES.map((ex) => (
                <button key={ex} type="button" dir="auto" onClick={() => { setClaim(ex); setOverrides({}) }}
                  className="source-text rounded-full border border-line bg-surface px-3 py-1 text-start text-xs hover:border-primary hover:text-primary">
                  {ex}
                </button>
              ))}
            </div>
          </Card>
        )}
        {find.isError && <p role="alert" className="text-xs text-danger">{t('common.error')}</p>}
        {find.data?.length === 0 && (
          <Card className="border-dashed p-4">
            <p className="text-[13px] font-medium">{t('prior.empty')}</p>
            <p className="mt-1 text-xs text-ink-muted">{t('prior.emptyHint')}</p>
          </Card>
        )}
        {matches.map((m) => <MatchCard key={m.factCheck.id} match={m} lng={lng} />)}
      </section>
    </div>
  )
}

export function MatchCard({ match, lng }: { match: FactCheckMatch; lng: string }) {
  const { t } = useTranslation()
  const f = match.factCheck
  const same = match.kind === 'same_claim'
  const differs = match.comparison.filter((c) => c.status === 'differs').map((c) => t(`prior.slot.${c.slot}`))
  const cell = (slot: string, v: string) => {
    if (slot === 'negation') return t(`prior.${v}`)
    if (slot === 'modality') return t(`prior.modality.${v}`)
    // "--MM-DD" = day and month without a year (server format) → shown as DD/MM, always left-to-right.
    if (slot === 'date' && v.startsWith('--')) return <bdi dir="ltr">{v.slice(2).split('-').reverse().join('/')}</bdi>
    if (slot === 'date') return <bdi dir="ltr">{v}</bdi>
    return v
  }
  return (
    <Card className="flex flex-col gap-3 p-4.5">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={same ? 'success' : 'warning'}>{t(`prior.kind.${match.kind}`)}</Badge>
        {f.dataset && <Badge>{f.dataset}</Badge>}
        {match.similarity != null && <span className="font-mono text-[11px] text-ink-muted" title={t('search.semanticTip')}>{t('prior.similarity', { s: match.similarity.toFixed(2) })}</span>}
        <span className="ms-auto text-xs text-ink-muted">
          <bdi>{f.publisher || t('viewer.unknown')}</bdi> ·{' '}
          {f.publishedAt ? formatDate(f.publishedAt, lng) : f.claimDate ? t('prior.claimDate', { date: formatDate(f.claimDate, lng) }) : t('search.dateUnknown')}
        </span>
      </div>
      <p className="source-text text-[15px] font-medium" dir={f.language === 'ar' ? 'rtl' : 'ltr'}>{f.claim}</p>
      {f.claimEn && f.claimEn !== f.claim && (
        <p className="text-xs text-ink-muted" dir="ltr"><span className="font-medium">{t('prior.translation')}</span> {f.claimEn}</p>
      )}
      <div className="flex items-center gap-2 text-xs text-ink-muted">
        {t('prior.verdict')}
        {f.verdictOriginal ? <Badge><bdi>{f.verdictOriginal}</bdi></Badge> : <span className="italic">{t('prior.noVerdict')}</span>}
        {f.verdictLabel && (
          <span className="ms-auto font-mono text-[10px]" title={t('prior.labelTip')}>{t('prior.internalLabel', { label: t(`prior.label.${f.verdictLabel}`) })}</span>
        )}
      </div>
      <div className="overflow-hidden rounded-sm border border-line">
        <table className="w-full text-xs">
          <thead className="bg-surface-muted text-ink-muted">
            <tr>
              {(['slot', 'ours', 'theirs', 'result'] as const).map((h) => <th key={h} scope="col" className="px-3 py-2 text-start font-medium">{t(`prior.table.${h}`)}</th>)}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {match.comparison.map((c) => (
              <tr key={c.slot}>
                <th scope="row" className="px-3 py-2 text-start font-medium">{t(`prior.slot.${c.slot}`)}</th>
                <td className="px-3 py-2" dir="auto">{cell(c.slot, c.ours)}</td>
                <td className="px-3 py-2" dir="auto">{cell(c.slot, c.theirs)}</td>
                <td className="px-3 py-1.5">
                  <Badge tone={c.status === 'match' ? 'success' : c.status === 'differs' ? 'danger' : 'neutral'}>{t(`prior.status.${c.status}`)}</Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!same && differs.length > 0 && (
        <p className="flex items-center gap-2 rounded-sm bg-warning-soft p-2.5 text-xs text-warning">
          <Icon name="info" size={14} />
          {t('prior.warnReuse', { slots: differs.join(lng === 'ar' ? '، ' : ', ') })}
        </p>
      )}
      {f.url && (
        <div className="flex justify-end">
          <a href={f.url} target="_blank" rel="noreferrer noopener" className="rounded-sm px-3.5 py-2 text-[13px] font-medium text-primary hover:bg-primary-soft">
            {t('prior.openSource')} ↗
          </a>
        </div>
      )}
    </Card>
  )
}
