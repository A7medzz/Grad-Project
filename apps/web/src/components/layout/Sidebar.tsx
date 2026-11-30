import { useTranslation } from 'react-i18next'
import { NavLink, useNavigate } from 'react-router-dom'
import { useCreateInvestigation, useInvestigations } from '../../api/hooks'
import { LANGUAGES } from '../../i18n'
import { formatRelative } from '../../lib/format'
import { Button } from '../ui'
import { Icon } from '../ui/Icon'

export function Sidebar() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const { data: investigations, isLoading } = useInvestigations()
  const create = useCreateInvestigation()
  const lng = i18n.resolvedLanguage ?? 'en'

  return (
    <aside className="flex w-62 shrink-0 flex-col gap-4 bg-sidebar p-4 text-white">
      <div className="flex items-center gap-2.5">
        <span className="grid size-7 place-items-center rounded-sm bg-primary font-arabic text-[15px] font-bold">ت</span>
        <span className="text-[15px] font-semibold">{t('app.brand')}</span>
      </div>

      <Button
        disabled={create.isPending}
        onClick={() =>
          create.mutate(t('nav.untitled'), { onSuccess: (inv) => navigate(`/investigations/${inv.id}/documents`) })
        }
      >
        <Icon name="plus" size={14} />
        {t('nav.newInvestigation')}
      </Button>

      <p className="text-[11px] font-medium tracking-wide text-sidebar-ink uppercase">{t('nav.investigations')}</p>
      <nav aria-label={t('nav.investigations')} className="-mt-2 flex flex-col gap-1 overflow-y-auto">
        {isLoading && <p className="px-3 text-xs text-sidebar-ink">{t('common.loading')}</p>}
        {investigations?.map((inv) => (
          <NavLink
            key={inv.id}
            to={`/investigations/${inv.id}/documents`}
            className={({ isActive }) =>
              `flex flex-col gap-0.5 rounded-sm px-3 py-2.5 transition-colors ${isActive ? 'bg-primary/45' : 'hover:bg-white/5'}`
            }
          >
            <span className="truncate text-[13px] font-medium">{inv.title}</span>
            <span className="text-[11px] text-sidebar-ink">
              {t('nav.documents', { count: inv.documentCount })} · {formatRelative(inv.updatedAt, lng)}
            </span>
          </NavLink>
        ))}
      </nav>

      <div className="mt-auto flex items-center gap-2">
        <Icon name="globe" size={14} className="text-sidebar-ink" />
        <div role="radiogroup" aria-label={t('nav.language')} className="flex gap-0.5 rounded-sm bg-white/10 p-[3px]">
          {LANGUAGES.map((l) => (
            <button
              key={l}
              type="button"
              role="radio"
              aria-checked={lng === l}
              lang={l}
              onClick={() => i18n.changeLanguage(l)}
              className={`rounded-[5px] px-2.5 py-1 text-xs font-semibold ${lng === l ? 'bg-primary' : 'text-sidebar-ink hover:text-white'}`}
            >
              {l === 'en' ? 'EN' : 'ع'}
            </button>
          ))}
        </div>
      </div>
      <div className="flex items-center gap-2.5">
        <span className="grid size-7.5 place-items-center rounded-full bg-ai text-[13px] font-semibold">{t('nav.userInitial')}</span>
        <span className="text-[13px]">{t('nav.user')}</span>
      </div>
    </aside>
  )
}
