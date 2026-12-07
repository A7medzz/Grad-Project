import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { originalFileUrl } from '../../api/client'
import { usePassages } from '../../api/hooks'
import type { DocumentVersion, Passage } from '../../api/types'
import { Badge, Button, Card, Segmented } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'
import { dirFor, formatDateTime, readableUrl } from '../../lib/format'

type View = 'original' | 'extracted' | 'side'

export function DocumentViewer({ investigationId, documents, selectedId, onSelect }: {
  investigationId: string
  documents: DocumentVersion[]
  selectedId: string | undefined
  onSelect: (id: string) => void
}) {
  const { t, i18n } = useTranslation()
  const lng = i18n.resolvedLanguage ?? 'en'
  const doc = documents.find((d) => d.id === selectedId) ?? documents[0]
  const { data: passages = [], isLoading } = usePassages(doc?.id, investigationId)
  const [view, setView] = useState<View>('extracted')
  const [activeId, setActiveId] = useState<string>()

  // An id from a previously selected document simply won't match, so this falls back to the first passage.
  const active = passages.find((p) => p.id === activeId) ?? passages[0]

  if (!doc) {
    return (
      <Card className="grid flex-1 place-items-center p-10 text-center">
        <div className="max-w-xs">
          <Icon name="file" size={28} className="mx-auto text-ink-muted" />
          <p className="mt-3 font-semibold">{t('viewer.empty')}</p>
          <p className="mt-1 text-[13px] text-ink-muted">{t('viewer.emptyHint')}</p>
        </div>
      </Card>
    )
  }

  const meta: Array<[string, string, boolean?]> = [
    [t('viewer.meta.sourceRole'), t(`viewer.role.${doc.sourceRole}`)],
    doc.fileName ? [t('viewer.meta.file'), doc.fileName] : [t('viewer.meta.url'), readableUrl(doc.canonicalUrl) ?? doc.outlet],
    [t('viewer.meta.language'), t(`viewer.lang.${doc.language}`)],
    [t('viewer.meta.published'), doc.publishedAt ? formatDateTime(doc.publishedAt, lng) : t('viewer.unknown'), !doc.publishedAt],
    [t('viewer.meta.retrieved'), formatDateTime(doc.retrievedAt, lng)],
    [t('viewer.meta.version'), `v${doc.version}`],
  ]

  return (
    <Card className="flex min-w-0 flex-1 flex-col overflow-hidden">
      <div className="flex flex-col gap-3.5 border-b border-line p-5">
        <div className="flex items-center gap-2.5">
          <Icon name="file" size={18} className="text-primary" />
          <h2 className="min-w-0 flex-1 truncate text-lg font-semibold" dir={dirFor(doc.language)}>{doc.title}</h2>
          {doc.investigationId && (
            <Link to={`../claims?doc=${doc.id}`} relative="path" className="rounded-sm px-2.5 py-1 text-xs font-medium text-primary hover:bg-primary-soft">
              {t('claims.summary.fromViewer')}
            </Link>
          )}
          {documents.length > 1 && (
            <select
              aria-label={t('viewer.document')}
              value={doc.id}
              onChange={(e) => onSelect(e.target.value)}
              className="max-w-48 rounded-sm border border-line bg-surface px-2 py-1 text-xs"
            >
              {documents.map((d) => <option key={d.id} value={d.id}>{d.fileName ?? d.title}</option>)}
            </select>
          )}
        </div>
        {doc.placeholder && <Badge tone="warning" className="self-start">{t('viewer.placeholder')}</Badge>}
        <dl className="flex flex-wrap gap-x-7 gap-y-3">
          {meta.map(([k, v, warn]) => (
            <div key={k}>
              <dt className="text-[11px] font-medium tracking-wide text-ink-muted uppercase">{k}</dt>
              <dd className={`mt-0.5 text-[13px] font-medium ${warn ? 'text-warning' : ''}`} dir="auto">{v}</dd>
            </div>
          ))}
        </dl>
      </div>

      <div className="flex items-center gap-2 border-b border-line px-5 py-3">
        <Segmented<View>
          label={t('viewer.viewLabel')}
          value={view}
          onChange={setView}
          options={[
            { value: 'original', label: t('viewer.view.original') },
            { value: 'extracted', label: t('viewer.view.extracted') },
            { value: 'side', label: t('viewer.view.side') },
          ]}
        />
        <span className="ms-auto text-xs text-ink-muted">
          {t('viewer.count', { count: passages.length })}
          {doc.pageCount ? ` · ${t('viewer.pages', { count: doc.pageCount })}` : ''}
        </span>
      </div>

      <div className={`min-h-0 flex-1 overflow-y-auto p-5 ${view === 'side' ? 'grid grid-cols-2 gap-4' : ''}`}>
        {isLoading && <p className="text-xs text-ink-muted">{t('common.loading')}</p>}
        {(view === 'original' || view === 'side') && <Original doc={doc} passages={passages} active={active} investigationId={investigationId} />}
        {(view === 'extracted' || view === 'side') && (
          <ol className="flex flex-col gap-3">
            {passages.map((p) => (
              <li key={p.id}>
                <button
                  type="button"
                  onClick={() => setActiveId(p.id)}
                  aria-pressed={p.id === active?.id}
                  className={`flex w-full gap-3.5 rounded-md border p-3.5 text-start transition-colors focus-visible:outline-2 focus-visible:outline-primary ${
                    p.id === active?.id ? 'border-primary bg-primary-soft' : 'border-line bg-surface hover:border-ink-muted/40'
                  }`}
                >
                  <span className="flex w-14 shrink-0 flex-col items-center gap-1">
                    <Badge tone={p.id === active?.id ? 'primary' : 'neutral'}>{p.page ? t('viewer.page', { page: p.page }) : t('viewer.noPage')}</Badge>
                    <span className="text-[11px] text-ink-muted">{t('viewer.paragraph', { n: p.paragraph })}</span>
                  </span>
                  <span className="source-text min-w-0 flex-1 text-[15px]" dir={dirFor(p.language)} lang={p.language === 'ar' ? 'ar' : undefined}>{p.text}</span>
                </button>
              </li>
            ))}
          </ol>
        )}
      </div>

      {active && (
        <div className="flex items-center gap-2.5 border-t border-line bg-surface-muted px-5 py-3.5">
          <p className="min-w-0 flex-1 truncate font-mono rtl:font-sans text-xs text-ink-muted">
            {t('viewer.cite')} · <bdi>{doc.fileName ?? readableUrl(doc.canonicalUrl) ?? doc.outlet}</bdi> · v{doc.version}
            {active.page ? ` · ${t('viewer.pageLabel', { page: active.page })}` : ''} · {t('viewer.chars', { start: active.charStart, end: active.charEnd })}
          </p>
          <Button variant="secondary" onClick={() => setView('original')}>{t('viewer.openOriginal')}</Button>
        </div>
      )}
    </Card>
  )
}

/** Original view. For text sources we highlight the exact span using stored offsets.
 *  For PDFs this is a stand-in until react-pdf renders the stored original page. */
function Original({ doc, passages, active, investigationId }: { doc: DocumentVersion; passages: Passage[]; active?: Passage; investigationId: string }) {
  const { t } = useTranslation()
  const pages = useMemo(() => {
    const m = new Map<number, Passage[]>()
    passages.forEach((p) => { if (p.page) m.set(p.page, [...(m.get(p.page) ?? []), p]) })
    return [...m.entries()].sort((a, b) => a[0] - b[0])
  }, [passages])

  // Real stored PDF, opened at the cited physical page by the browser's PDF viewer.
  const fileUrl = doc.fileName ? originalFileUrl(doc.id, investigationId, active?.page) : null
  if (fileUrl) {
    return (
      <div className="flex h-full min-h-[560px] flex-col gap-2">
        <p className="text-xs text-ink-muted">{t('viewer.pdfOriginal', { page: active?.page ?? 1 })}</p>
        <iframe key={fileUrl} src={fileUrl} title={t('viewer.pageLabel', { page: active?.page ?? 1 })} className="min-h-[520px] w-full flex-1 rounded-sm border border-line bg-white" />
      </div>
    )
  }
  if (doc.fileName && pages.length) {
    return (
      <div className="flex flex-col gap-4">
        <p className="text-xs text-ink-muted">{t('viewer.pdfPreviewNote')}</p>
        {pages.map(([page, ps]) => (
          <section key={page} aria-label={t('viewer.pageLabel', { page })} className={`rounded-sm border bg-white p-6 shadow-sm ${active?.page === page ? 'border-primary' : 'border-line'}`}>
            <p className="mb-3 text-[11px] font-medium text-ink-muted">{t('viewer.pageLabel', { page })} / {doc.pageCount}</p>
            {ps.map((p) => (
              <p key={p.id} className="source-text mb-2 text-sm" dir={dirFor(p.language)}>
                {p.id === active?.id ? <mark>{p.text}</mark> : p.text}
              </p>
            ))}
          </section>
        ))}
      </div>
    )
  }

  const text = doc.originalText
  const a = active && active.charEnd <= text.length ? active : undefined
  return (
    <div className="source-text rounded-sm border border-line bg-white p-6 text-sm whitespace-pre-wrap" dir={dirFor(doc.language)}>
      {a ? <>{text.slice(0, a.charStart)}<mark>{text.slice(a.charStart, a.charEnd)}</mark>{text.slice(a.charEnd)}</> : text}
    </div>
  )
}
