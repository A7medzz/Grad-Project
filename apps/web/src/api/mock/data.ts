// Seed data for UI development. Outlets use the reserved `.example` domain so
// nothing here imitates a real publisher.
import type { DocumentVersion, FactCheck, Investigation, Job, Passage } from '../types'
import { detectLanguage, extractSlots, normalize } from './nlp'

export const INV_FUEL = 'inv-fuel'
// Relative timestamps so "edited 2h ago" stays true whenever the demo runs.
const ago = (hours: number) => new Date(Date.now() - hours * 3600_000).toISOString()

export const investigations: Investigation[] = [
  { id: INV_FUEL, title: 'Fuel price decision – Nov 2026', updatedAt: ago(2), documentCount: 0, revision: 3, notes: '' },
  { id: 'inv-climate', title: 'Climate summit coverage', updatedAt: ago(26), documentCount: 0, revision: 1, notes: '' },
  { id: 'inv-health', title: 'Health minister statements', updatedAt: ago(70), documentCount: 0, revision: 1, notes: '' },
]

function mkPassages(versionId: string, items: Array<[number | null, number, string]>, original: string): Passage[] {
  return items.map(([page, paragraph, text], i) => {
    const start = Math.max(0, original.indexOf(text))
    return {
      id: `${versionId}-p${i + 1}`,
      versionId,
      page,
      paragraph,
      charStart: start,
      charEnd: start + text.length,
      text,
      normalizedText: normalize(text),
      language: detectLanguage(text),
    }
  })
}

const ministryText = [
  'أعلنت وزارة البترول اليوم رفع أسعار البنزين بنسبة 25٪ اعتباراً من الأول من ديسمبر 2026.',
  'وأوضح البيان أن القرار لا يشمل السولار المستخدم في النقل العام.',
  'وأشار المتحدث إلى أن آخر زيادة مماثلة كانت في عام 2024 بنسبة 15٪.',
]

export const documents: DocumentVersion[] = [
  {
    id: 'ver-ministry-1', documentId: 'doc-ministry', investigationId: INV_FUEL,
    title: 'بيان وزارة البترول بشأن أسعار الوقود', outlet: 'ministry-statement.pdf',
    sourceRole: 'claim_source', origin: 'user_upload', language: 'ar', fileName: 'ministry-statement.pdf', pageCount: 12,
    publishedAt: null, retrievedAt: '2026-11-30T14:02:00Z', version: 1, originalText: ministryText.join('\n\n'),
  },
  {
    id: 'ver-gulf-1', documentId: 'doc-gulf', investigationId: null,
    title: 'Government raises gasoline prices by 25% from December', outlet: 'gulf-daily.example',
    sourceRole: 'candidate_evidence', origin: 'url_fetch', language: 'en', canonicalUrl: 'https://gulf-daily.example/economy/fuel-25',
    publishedAt: '2026-11-29T08:00:00Z', retrievedAt: '2026-11-30T10:00:00Z', version: 1,
    originalText: 'The petroleum ministry said gasoline prices will rise by 25 percent starting 1 December 2026, while diesel used for public transport is exempt.',
  },
  {
    id: 'ver-alyoum-1', documentId: 'doc-alyoum', investigationId: null,
    title: 'وزارة البترول: الزيادة لا تشمل السولار', outlet: 'alyoum-news.example',
    sourceRole: 'candidate_evidence', origin: 'url_fetch', language: 'ar', canonicalUrl: 'https://alyoum-news.example/economy/diesel',
    publishedAt: '2026-11-30T07:30:00Z', retrievedAt: '2026-11-30T10:05:00Z', version: 1,
    originalText: 'وأوضح البيان أن القرار لا يشمل السولار المستخدم في النقل العام، وأن الأسعار الجديدة تُطبَّق من الأول من ديسمبر.',
  },
  {
    id: 'ver-energy-1', documentId: 'doc-energy', investigationId: null,
    title: 'Fuel prices: what changed since 2024', outlet: 'energy-watch.example',
    sourceRole: 'candidate_evidence', origin: 'url_fetch', language: 'en', canonicalUrl: 'https://energy-watch.example/fuel-history',
    publishedAt: null, retrievedAt: '2026-11-30T10:07:00Z', version: 1,
    originalText: 'The last comparable increase, in 2024, was 15 percent and applied to all fuel types, including diesel.',
  },
]

export const passages: Passage[] = [
  ...mkPassages('ver-ministry-1', [[3, 2, ministryText[0]], [3, 3, ministryText[1]], [4, 1, ministryText[2]]], documents[0].originalText),
  ...documents.slice(1).map((d) => mkPassages(d.id, [[null, 1, d.originalText]], d.originalText)[0]),
]

export const jobs: Job[] = [
  { id: 'job-1', investigationId: INV_FUEL, inputKind: 'url', label: 'alyoum-news.example/economy/fuel-2026', state: 'running', progress: 58, messageKey: 'jobs.msg.fetching', createdAt: '2026-11-30T14:05:00Z' },
  { id: 'job-2', investigationId: INV_FUEL, inputKind: 'pdf', label: 'ministry-statement.pdf', state: 'succeeded', progress: 100, outcome: 'ok', messageKey: 'jobs.msg.extracted', documentId: 'ver-ministry-1', createdAt: '2026-11-30T14:01:00Z' },
  { id: 'job-3', investigationId: INV_FUEL, inputKind: 'pdf', label: 'scan-2024.pdf', state: 'succeeded', progress: 100, outcome: 'unsupported', messageKey: 'jobs.msg.imageOnly', createdAt: '2026-11-30T13:58:00Z' },
  { id: 'job-4', investigationId: INV_FUEL, inputKind: 'url', label: 'http://169.254.169.254/latest', state: 'failed', progress: 0, outcome: 'rejected', messageKey: 'jobs.msg.blocked', createdAt: '2026-11-30T13:55:00Z' },
]

const fc = (f: Omit<FactCheck, 'slots'>): FactCheck => ({ ...f, slots: extractSlots(f.claim) })

export const factChecks: FactCheck[] = [
  fc({ id: 'fc-1', claim: 'وزارة البترول ترفع أسعار البنزين بنسبة 25٪ بدءاً من ديسمبر 2026', language: 'ar', publisher: 'fact-archive-ar.example', publishedAt: '2026-12-02', verdictOriginal: '«صحيح»', url: 'https://fact-archive-ar.example/checks/1' }),
  fc({ id: 'fc-2', claim: 'The petroleum ministry raised gasoline prices by 15% in March 2024', language: 'en', publisher: 'factcheck-desk.example', publishedAt: '2024-03-14', verdictOriginal: '“Mostly true”', url: 'https://factcheck-desk.example/2024/fuel' }),
  fc({ id: 'fc-3', claim: 'Electricity tariffs will double next year', language: 'en', publisher: 'factcheck-desk.example', publishedAt: '2025-06-01', verdictOriginal: '“Misleading”', url: 'https://factcheck-desk.example/2025/power' }),
]
