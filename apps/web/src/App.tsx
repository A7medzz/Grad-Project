import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, Route, Routes } from 'react-router-dom'
import { API_BASE, usingMock } from './api/client'
import { useInvestigations, useStats } from './api/hooks'
import { InvestigationLayout } from './components/layout/InvestigationLayout'
import { Sidebar } from './components/layout/Sidebar'
import { AssessmentPage } from './features/assessment/AssessmentPage'
import { ClaimsPage } from './features/claims/ClaimsPage'
import { ComparePage } from './features/compare/ComparePage'
import { PriorChecksPage } from './features/factchecks/PriorChecksPage'
import { DocumentsPage } from './features/intake/DocumentsPage'
import { SearchPage } from './features/search/SearchPage'
import { ReactionsPage } from './features/reactions/ReactionsPage'
import { SocialPage } from './features/social/SocialPage'

function StatusBanner() {
  const { t } = useTranslation()
  const stats = useStats()
  if (usingMock) return <Banner tone="warning">{t('app.mockBanner')}</Banner>
  if (stats.isError) return <Banner tone="danger">{t('app.apiDown', { url: API_BASE })}</Banner>
  if (stats.data && !stats.data.semanticIndex.ready) return <Banner tone="warning">{t('app.semanticBuilding')}</Banner>
  return null
}

function Banner({ tone, children }: { tone: 'warning' | 'danger'; children: ReactNode }) {
  const cls = tone === 'danger' ? 'bg-danger-soft text-danger' : 'bg-warning-soft text-warning'
  return <p className={`px-4 py-1 text-center text-xs ${cls}`} role="status" dir="auto">{children}</p>
}

function Home() {
  const { t } = useTranslation()
  const { data, isLoading } = useInvestigations()
  if (isLoading) return <p className="p-8 text-sm text-ink-muted">{t('common.loading')}</p>
  if (data?.length) return <Navigate to={`/investigations/${data[0].id}/documents`} replace />
  return <p className="p-8 text-sm text-ink-muted">{t('inv.none')}</p>
}

export default function App() {
  return (
    <div className="flex h-screen flex-col">
      <StatusBanner />
      <div className="flex min-h-0 flex-1">
        <Sidebar />
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/investigations/:investigationId" element={<InvestigationLayout />}>
            <Route index element={<Navigate to="documents" replace />} />
            <Route path="documents" element={<DocumentsPage />} />
            <Route path="search" element={<SearchPage />} />
            <Route path="claims" element={<ClaimsPage />} />
            <Route path="prior-checks" element={<PriorChecksPage />} />
            <Route path="assessment" element={<AssessmentPage />} />
            <Route path="compare" element={<ComparePage />} />
            <Route path="reactions" element={<ReactionsPage />} />
            <Route path="social" element={<SocialPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </div>
  )
}
