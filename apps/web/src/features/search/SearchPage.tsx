import { type FormEvent, type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router-dom'
import { useAttached, useSearch, useStats, useToggleAttached } from '../../api/hooks'
import type { SearchFilters, SearchResult } from '../../api/types'
import { Badge, Button, Card, Spinner } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'
import { dirFor, formatDate, readableUrl } from '../../lib/format'

// Queries that exercise each dataset and language direction (see eval report).
const EXAMPLES = [
  'ظهور نبع مياه وتصاعد نار من نفس المكان في مكة المكرمة',
  'water and fire coming out of a spring in Mecca',
  'لقاح كورونا يغير الحمض النووي',
  'Did Hunter Biden have experience in the energy sector before joining Burisma?',
]

export function SearchPage() {
  const { investigationId = '' } = useParams()
  const { t, i18n } = useTranslation()
  const search = useSearch(investigationId)
  const stats = useStats()
  const [query, setQuery] = useState('')
  const [filters, setFilters] = useState<SearchFilters>({ languages: ['ar', 'en'], includeUnknownDates: true, scope: 'all' })

  const run = (e?: FormEvent, f = filters, qtext = query) => {
    e?.preventDefault()
    if (qtext.trim()) search.mutate({ query: qtext, filters: f })
  }
  const update = (patch: Partial<SearchFilters>) => {
    const f = { ...filters, ...patch }
    setFilters(f)
    if (search.data) run(undefined, f)
  }
  const toggleLang = (l: 'ar' | 'en') => {
    const has = filters.languages.includes(l)
    if (has && filters.languages.length === 1) return
    update({ languages: has ? filters.languages.filter((x) => x !== l) : [...filters.languages, l] })
  }

  const data = search.data
  const counts = data && {
    en: data.results.filter((r) => r.document.language === 'en').length,
    ar: data.results.filter((r) => r.document.language === 'ar').length,
  }
  const nf = new Intl.NumberFormat(i18n.resolvedLanguage)
  const corpus = stats.data && Object.entries(stats.data.documents).map(([k, v]) => `${k} ${nf.format(v)}`).join(' · ')

  return (
    <div className="flex flex-col gap-5">
      <Card className="flex flex-col gap-3.5 p-5">
        <form onSubmit={run} role="search" className="flex items-center gap-3">
          <label className="flex flex-1 items-center gap-2.5 rounded-md border-[1.5px] border-primary px-3.5 focus-within:ring-2 focus-within:ring-primary/30">
            <Icon name="search" size={18} className="text-primary" />
            <span className="sr-only">{t('search.label')}</span>
            <input value={query} onChange={(e) => setQuery(e.target.value)} dir="auto" placeholder={t('search.placeholder')} className="source-text w-full bg-transparent py-3 text-[15px] focus:outline-none" />
            <Badge className="hidden lg:inline-flex">{t('search.hint')}</Badge>
          </label>
          <Button type="submit" disabled={search.isPending || !query.trim()}>
            {search.isPending && <Spinner />}
            {t('search.submit')}
          </Button>
        </form>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-medium text-ink-muted">{t('search.filters')}</span>
          {(['ar', 'en'] as const).map((l) => (
            <Chip key={l} on={filters.languages.includes(l)} onClick={() => toggleLang(l)}>{t(`viewer.lang.${l}`)}</Chip>
          ))}
          <Chip on={filters.includeUnknownDates} onClick={() => update({ includeUnknownDates: !filters.includeUnknownDates })}>{t('search.unknownDates')}</Chip>
          <Chip on={filters.scope === 'investigation'} onClick={() => update({ scope: filters.scope === 'all' ? 'investigation' : 'all' })}>
            {t('search.scope.investigationOnly')}
          </Chip>
          <span className="ms-auto text-ink-muted">{t('search.ranking')}</span>
        </div>
        {stats.data && (
          <p className="text-xs text-ink-muted">
            {t('search.corpus', { passages: nf.format(stats.data.passages) })} <bdi>{corpus}</bdi>
          </p>
        )}
      </Card>

      {!data && !search.isPending && (
        <Card className="border-dashed p-6">
          <p className="font-medium">{t('search.idle')}</p>
          <p className="mt-1 text-[13px] text-ink-muted">{t('search.idleHint')}</p>
          <p className="mt-4 text-xs font-medium text-ink-muted">{t('search.tryExamples')}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button key={ex} type="button" dir="auto" onClick={() => { setQuery(ex); run(undefined, filters, ex) }}
                className="source-text rounded-full border border-line bg-surface px-3 py-1 text-xs hover:border-primary hover:text-primary">
                {ex}
              </button>
            ))}
          </div>
        </Card>
      )}
      {search.isError && <p role="alert" className="text-xs text-danger">{t('common.error')}</p>}

      {data && counts && (
        <>
          <div className="flex items-center gap-2.5">
            <p className="text-[13px] text-ink-muted">{t('search.summary', { total: data.results.length, en: counts.en, ar: counts.ar })}</p>
            {data.partial && (
              <Badge tone="warning" className="ms-auto">
                {data.failedConnectors.includes('semantic-index') ? t('search.semanticMissing') : t('search.partial', { list: data.failedConnectors.join(', ') })}
              </Badge>
            )}
          </div>
          {data.results.length === 0 ? (
            <Card className="border-dashed p-8 text-center">
              <p className="font-medium">{t('search.empty')}</p>
              <p className="mt-1 text-[13px] text-ink-muted">{t('search.emptyHint')}</p>
            </Card>
          ) : (
            <ol className="flex flex-col gap-3">
              {data.results.map((r) => <ResultCard key={r.passage.id} result={r} investigationId={investigationId} />)}
            </ol>
          )}
        </>
      )}
    </div>
  )
}

function ResultCard({ result, investigationId }: { result: SearchResult; investigationId: string }) {
  const { t, i18n } = useTranslation()
  const lng = i18n.resolvedLanguage ?? 'en'
  const { document: d, passage: p, signals } = result
  const { data: attached = [] } = useAttached(investigationId)
  const toggle = useToggleAttached(investigationId)
  const [open, setOpen] = useState(false)
  const isAttached = attached.includes(p.id)
  const dir = dirFor(p.language === 'mixed' ? d.language : p.language)

  return (
    <li>
      <Card className="flex flex-col gap-2.5 p-4.5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge tone={d.language === 'ar' ? 'success' : 'primary'}>{t(`viewer.lang.${d.language}`)}</Badge>
          <span className="font-medium" dir="ltr">{d.outlet}</span>
          <span className="text-ink-muted">·</span>
          {d.publishedAt ? <span className="text-ink-muted">{formatDate(d.publishedAt, lng)}</span> : <Badge tone="warning">{t('search.dateUnknown')}</Badge>}
          {d.investigationId ? <Badge><Icon name="lock" size={11} />{t('search.private')}</Badge> : d.dataset && <Badge>{d.dataset}</Badge>}
          <Badge>{t(`viewer.role.${d.sourceRole}`)}</Badge>
          <span className="ms-auto flex items-center gap-1.5 font-mono text-[11px] text-ink-muted rtl:font-sans">
            {signals?.keywordRank != null && <span title={t('search.keywordTip')}>{t('search.keyword', { n: signals.keywordRank })}</span>}
            {signals?.semanticScore != null && <span title={t('search.semanticTip')}>{t('search.semantic', { s: signals.semanticScore.toFixed(2) })}</span>}
            <span>{t('search.rank', { n: result.rank })}</span>
          </span>
        </div>
        <h3 className="source-text text-base font-semibold" dir={dirFor(d.language)}>{d.title}</h3>
        <p className={`source-text text-sm text-ink-muted ${open ? '' : 'line-clamp-3'}`} dir={dir}>{p.text}</p>
        {open && (
          <p className="font-mono text-[11px] text-ink-muted rtl:font-sans">
            {t('viewer.cite')} · <bdi>{readableUrl(d.canonicalUrl) ?? d.fileName ?? d.id}</bdi> · v{d.version}
            {p.page ? ` · ${t('viewer.pageLabel', { page: p.page })}` : ''} · {t('viewer.chars', { start: p.charStart, end: p.charEnd })}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <Badge>{t('search.passage', { n: p.paragraph })}</Badge>
          <Badge>{t('search.retrieved', { date: formatDate(d.retrievedAt, lng) })}</Badge>
          {d.canonicalUrl && (
            <a href={d.canonicalUrl} target="_blank" rel="noreferrer noopener" className="ms-auto rounded-sm px-2 py-1 text-xs font-medium text-primary hover:bg-primary-soft">
              {t('search.source')} ↗
            </a>
          )}
          <Button variant="ghost" className={d.canonicalUrl ? '' : 'ms-auto'} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
            {open ? t('search.hide') : t('search.open')}
          </Button>
          <Button variant={isAttached ? 'primary' : 'secondary'} aria-pressed={isAttached} disabled={toggle.isPending} onClick={() => toggle.mutate(p.id)}>
            {isAttached ? t('search.used') : t('search.use')}
          </Button>
        </div>
      </Card>
    </li>
  )
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={`rounded-full border px-2.5 py-1 transition-colors ${on ? 'border-primary bg-primary-soft text-primary' : 'border-line bg-surface text-ink-muted hover:text-ink'}`}
    >
      {children}
    </button>
  )
}
