import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet, useParams } from 'react-router-dom'
import { ApiError } from '../../api/client'
import { useInvestigation, useUpdateInvestigation } from '../../api/hooks'
import { Button } from '../ui'
import { Icon } from '../ui/Icon'

const TABS = [
  { path: 'documents', key: 'tabs.documents', feature: 'F02' },
  { path: 'search', key: 'tabs.search', feature: 'F01' },
  { path: 'claims', key: 'tabs.claims', feature: 'F03' },
  { path: 'prior-checks', key: 'tabs.priorChecks', feature: 'F04' },
  { path: 'assessment', key: 'tabs.assessment', feature: 'F05' },
  { path: 'compare', key: 'tabs.compare', feature: 'F06' },
  { path: 'reactions', key: 'tabs.reactions', feature: 'F07' },
  { path: 'social', key: 'tabs.social', feature: 'F05–F07' },
] as const

export function InvestigationLayout() {
  const { investigationId = '' } = useParams()
  const { t } = useTranslation()
  const { data: inv, isError } = useInvestigation(investigationId)
  const [notesOpen, setNotesOpen] = useState(false)

  if (isError) {
    return (
      <div className="grid flex-1 place-items-center p-8 text-center">
        <div>
          <p className="font-semibold">{t('inv.notFound')}</p>
          <p className="mt-1 text-sm text-ink-muted">{t('inv.notFoundHint')}</p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <header className="flex items-center gap-3 border-b border-line bg-surface px-8 py-4">
        <div className="min-w-0">
          <p className="text-xs text-ink-muted">{t('inv.crumb')}</p>
          <div className="mt-1 flex items-center gap-2.5">
            {inv ? <TitleEditor key={inv.id + inv.revision} id={inv.id} title={inv.title} revision={inv.revision} /> : <span className="h-7 w-64 animate-pulse rounded bg-surface-muted" />}
            <span className="inline-flex items-center gap-1 rounded-full bg-surface-muted px-2 py-0.5 text-xs font-medium text-ink-muted">
              <Icon name="lock" size={12} />
              {t('inv.private')}
            </span>
          </div>
        </div>
        <Button variant="secondary" className="ms-auto" aria-expanded={notesOpen} onClick={() => setNotesOpen((o) => !o)}>
          <Icon name="notes" size={14} />
          {t('inv.notes')}
        </Button>
      </header>

      <nav aria-label={t('tabs.label')} className="flex gap-7 border-b border-line bg-surface px-8">
        {TABS.map((tab) => (
          <NavLink
            key={tab.path}
            to={tab.path}
            className={({ isActive }) =>
              `-mb-px flex items-center gap-1.5 border-b-2 py-3 text-sm font-medium transition-colors ${
                isActive ? 'border-primary text-primary' : 'border-transparent text-ink-muted hover:text-ink'
              }`
            }
          >
            {t(tab.key)}
            <span className="font-mono text-[10px] text-ink-muted" dir="ltr">{tab.feature}</span>
          </NavLink>
        ))}
      </nav>

      <div className="flex min-h-0 flex-1">
        <main className="min-w-0 flex-1 overflow-y-auto p-8">
          <Outlet />
        </main>
        {notesOpen && inv && <NotesPanel key={inv.id} id={inv.id} notes={inv.notes} revision={inv.revision} onClose={() => setNotesOpen(false)} />}
      </div>
    </div>
  )
}

function TitleEditor({ id, title, revision }: { id: string; title: string; revision: number }) {
  const { t } = useTranslation()
  const update = useUpdateInvestigation(id)
  const [value, setValue] = useState(title)
  const commit = () => {
    const v = value.trim()
    if (!v) return setValue(title)
    if (v !== title) update.mutate({ title: v, revision })
  }
  return (
    <input
      aria-label={t('inv.rename')}
      value={value}
      onChange={(e) => setValue(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') e.currentTarget.blur()
        if (e.key === 'Escape') { setValue(title); e.currentTarget.blur() }
      }}
      dir="auto"
      className="min-w-0 rounded-sm border border-transparent bg-transparent px-1 -ms-1 text-xl font-semibold hover:border-line focus:border-primary focus:outline-none"
      style={{ width: `${Math.max(value.length, 8) + 2}ch` }}
    />
  )
}

function NotesPanel({ id, notes, revision, onClose }: { id: string; notes: string; revision: number; onClose: () => void }) {
  const { t } = useTranslation()
  const update = useUpdateInvestigation(id)
  const [value, setValue] = useState(notes)
  const conflict = update.error instanceof ApiError && update.error.code === 'revision_conflict'
  return (
    <aside aria-label={t('inv.notes')} className="flex w-80 shrink-0 flex-col gap-3 border-s border-line bg-surface p-5">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">{t('inv.notes')}</h2>
        <button type="button" onClick={onClose} aria-label={t('common.close')} className="rounded p-1 text-ink-muted hover:bg-surface-muted">
          <Icon name="x" size={14} />
        </button>
      </div>
      <textarea
        value={value}
        onChange={(e) => setValue(e.target.value)}
        dir="auto"
        placeholder={t('inv.notesPlaceholder')}
        className="min-h-60 flex-1 resize-none rounded-sm border border-line p-3 text-sm focus:border-primary focus:outline-none"
      />
      {conflict && <p className="text-xs text-danger">{t('inv.conflict')}</p>}
      <div className="flex items-center gap-2">
        <span className="text-xs text-ink-muted">{update.isSuccess && value === update.data?.notes ? t('inv.saved') : ''}</span>
        <Button className="ms-auto" disabled={update.isPending || value === notes} onClick={() => update.mutate({ notes: value, revision })}>
          {t('inv.save')}
        </Button>
      </div>
    </aside>
  )
}
