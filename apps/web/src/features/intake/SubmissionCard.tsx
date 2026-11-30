import { type FormEvent, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSubmitDocument } from '../../api/hooks'
import type { SubmitInput } from '../../api/types'
import { Badge, Button, Card, Segmented, Spinner } from '../../components/ui'
import { Icon } from '../../components/ui/Icon'
import { type IntakeError, LIMITS, validatePdf, validateText, validateUrl } from './validation'

type Kind = SubmitInput['kind']

export function SubmissionCard({ investigationId }: { investigationId: string }) {
  const { t } = useTranslation()
  const submit = useSubmitDocument(investigationId)
  const [kind, setKind] = useState<Kind>('url')
  const [text, setText] = useState('')
  const [title, setTitle] = useState('')
  const [url, setUrl] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<IntakeError | null>(null)
  const [dragging, setDragging] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    let err: IntakeError | null
    let input: SubmitInput
    if (kind === 'text') { err = validateText(text); input = { kind, text, title } }
    else if (kind === 'url') { err = validateUrl(url); input = { kind, url: url.trim() } }
    else { err = await validatePdf(file); input = { kind, file: file! } }
    setError(err)
    if (err) return
    submit.mutate(input, {
      onSuccess: () => { setText(''); setTitle(''); setUrl(''); setFile(null) },
    })
  }

  const errorId = 'intake-error'
  const field = 'w-full rounded-sm border bg-surface px-3 py-2.5 text-[13px] focus:outline-none focus:ring-2 focus:ring-primary/30'
  const border = error ? 'border-danger' : 'border-line focus:border-primary'

  return (
    <Card className="flex flex-col gap-4 p-5">
      <div>
        <h2 className="text-base font-semibold">{t('intake.title')}</h2>
        <p className="mt-1 text-[13px] leading-relaxed text-ink-muted">{t('intake.subtitle')}</p>
      </div>

      <Segmented<Kind>
        label={t('intake.kindLabel')}
        value={kind}
        onChange={(k) => { setKind(k); setError(null) }}
        options={[
          { value: 'text', label: t('intake.kind.text') },
          { value: 'url', label: t('intake.kind.url') },
          { value: 'pdf', label: 'PDF' },
        ]}
      />

      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        {kind === 'text' && (
          <>
            <label className="flex flex-col gap-1.5 text-xs font-medium">
              {t('intake.titleLabel')}
              <input value={title} onChange={(e) => setTitle(e.target.value)} dir="auto" className={`${field} border-line focus:border-primary font-normal`} />
            </label>
            <label className="flex flex-col gap-1.5 text-xs font-medium">
              {t('intake.textLabel')}
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                dir="auto"
                rows={7}
                placeholder={t('intake.textPlaceholder')}
                aria-invalid={!!error}
                aria-describedby={error ? errorId : undefined}
                className={`${field} ${border} source-text resize-y font-normal`}
              />
              <span className="font-normal text-ink-muted">{t('intake.charCount', { n: text.length.toLocaleString(), max: LIMITS.textChars.toLocaleString() })}</span>
            </label>
          </>
        )}

        {kind === 'url' && (
          <label className="flex flex-col gap-1.5 text-xs font-medium">
            {t('intake.urlLabel')}
            <span className={`flex items-center gap-2 rounded-sm border px-3 ${border} focus-within:ring-2 focus-within:ring-primary/30`}>
              <Icon name="link" size={14} className="text-primary" />
              <input
                type="url"
                inputMode="url"
                dir="ltr"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://alyoum-news.example/economy/fuel-2026"
                aria-invalid={!!error}
                aria-describedby={error ? errorId : 'url-help'}
                className="w-full bg-transparent py-2.5 text-[13px] font-normal focus:outline-none"
              />
            </span>
            <span id="url-help" className="font-normal text-ink-muted">{t('intake.urlHelp')}</span>
          </label>
        )}

        {kind === 'pdf' && (
          <div
            onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => { e.preventDefault(); setDragging(false); setFile(e.dataTransfer.files[0] ?? null); setError(null) }}
            className={`flex flex-col items-center gap-2 rounded-sm border border-dashed p-6 text-center transition-colors ${
              dragging ? 'border-primary bg-primary-soft' : error ? 'border-danger bg-danger-soft/40' : 'border-line bg-surface-muted'
            }`}
          >
            <Icon name="upload" className="text-ink-muted" />
            {file ? (
              <p className="text-[13px] font-medium" dir="auto">{file.name} · {(file.size / 1024 / 1024).toFixed(1)} MB</p>
            ) : (
              <p className="text-[13px] text-ink-muted">{t('intake.pdfDrop')}</p>
            )}
            <Button variant="secondary" onClick={() => fileRef.current?.click()}>{t('intake.pdfChoose')}</Button>
            <input ref={fileRef} type="file" accept="application/pdf,.pdf" hidden onChange={(e) => { setFile(e.target.files?.[0] ?? null); setError(null) }} />
          </div>
        )}

        {kind !== 'text' && (
          <div className="flex flex-wrap gap-1.5">
            <Badge>{t('intake.limits.size')}</Badge>
            <Badge>{t('intake.limits.pages')}</Badge>
            <Badge>{t('intake.limits.textOnly')}</Badge>
          </div>
        )}

        {error && <p id={errorId} role="alert" className="text-xs text-danger">{t(`intake.err.${error}`)}</p>}
        {submit.isError && <p role="alert" className="text-xs text-danger">{t('common.error')}</p>}

        <div className="flex items-center gap-1.5 text-xs text-ink-muted">
          <Icon name="lock" size={13} />
          {t('intake.private')}
          <Button type="submit" className="ms-auto" disabled={submit.isPending}>
            {submit.isPending && <Spinner />}
            {t('intake.submit')}
          </Button>
        </div>
      </form>
    </Card>
  )
}
