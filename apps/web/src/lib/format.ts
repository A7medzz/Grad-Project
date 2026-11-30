import type { Lang } from '../api/types'

export function formatDateTime(iso: string, lng: string) {
  return new Intl.DateTimeFormat(lng === 'ar' ? 'ar-EG' : 'en-GB', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso))
}

export function formatDate(iso: string, lng: string) {
  return new Intl.DateTimeFormat(lng === 'ar' ? 'ar-EG' : 'en-GB', { dateStyle: 'medium' }).format(new Date(iso))
}

export function formatRelative(iso: string, lng: string) {
  const diff = (new Date(iso).getTime() - Date.now()) / 1000
  const rtf = new Intl.RelativeTimeFormat(lng, { numeric: 'auto' })
  const abs = Math.abs(diff)
  if (abs < 3600) return rtf.format(Math.round(diff / 60), 'minute')
  if (abs < 86400) return rtf.format(Math.round(diff / 3600), 'hour')
  return rtf.format(Math.round(diff / 86400), 'day')
}

/** Direction for a piece of source content, independent of the UI language. */
export function dirFor(lang: Lang): 'rtl' | 'ltr' | 'auto' {
  return lang === 'ar' ? 'rtl' : lang === 'en' ? 'ltr' : 'auto'
}

/** Percent-encoded URLs (common for Arabic slugs) shown as readable text; the link itself is unchanged. */
export function readableUrl(url: string | null | undefined): string | null {
  if (!url) return null
  try { return decodeURI(url) } catch { return url }
}
