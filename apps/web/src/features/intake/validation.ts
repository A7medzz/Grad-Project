import { checkUrl } from '../../api/mock/server'

// Client-side limits mirror DEC-04 proposals; the server enforces the real ones.
export const LIMITS = { textChars: 50_000, pdfBytes: 20 * 1024 * 1024, pdfPages: 200 }

export type IntakeError = 'empty' | 'tooLong' | 'badUrl' | 'scheme' | 'blocked' | 'notPdf' | 'tooBig'

export function validateText(text: string): IntakeError | null {
  if (!text.trim()) return 'empty'
  if (text.length > LIMITS.textChars) return 'tooLong'
  return null
}

export function validateUrl(url: string): IntakeError | null {
  if (!url.trim()) return 'empty'
  const r = checkUrl(url.trim())
  return r === 'ok' ? null : r === 'invalid' ? 'badUrl' : r
}

/** Checks the size and the `%PDF-` signature, not just the extension. */
export async function validatePdf(file: File | null): Promise<IntakeError | null> {
  if (!file) return 'empty'
  if (file.size > LIMITS.pdfBytes) return 'tooBig'
  const head = await file.slice(0, 5).text()
  return head === '%PDF-' ? null : 'notPdf'
}
