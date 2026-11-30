import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useDocuments } from '../../api/hooks'
import { DocumentViewer } from './DocumentViewer'
import { JobsCard } from './JobsCard'
import { SubmissionCard } from './SubmissionCard'

export function DocumentsPage() {
  const { investigationId = '' } = useParams()
  const { data: documents = [] } = useDocuments(investigationId)
  const [selected, setSelected] = useState<string>()

  return (
    <div className="flex h-full min-h-[640px] gap-6">
      <div className="flex w-110 shrink-0 flex-col gap-6 overflow-y-auto">
        <SubmissionCard investigationId={investigationId} />
        <JobsCard investigationId={investigationId} onOpenDocument={setSelected} />
      </div>
      <DocumentViewer investigationId={investigationId} documents={documents} selectedId={selected} onSelect={setSelected} />
    </div>
  )
}
