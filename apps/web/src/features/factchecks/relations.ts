import type { FactCheckMatch, MatchRelation, VerdictLabel } from '../../api/types'
import type { TFunction } from 'i18next'
import type { Tone } from '../../components/ui'

export const RELATIONS: MatchRelation[] = ['same_claim', 'different_details', 'same_topic', 'loosely_related']

const TOPIC_FLOOR = 0.5 // core/nlp.py SAME_CLAIM_MIN_TOPIC_COSINE

/** Runs saved before `relation` existed only carry `kind`; derive the same grouping the server uses now. */
export function relationOf(m: FactCheckMatch): MatchRelation {
  if (m.relation) return m.relation
  if (m.kind === 'same_claim') return 'same_claim'
  const onTopic = m.similarity != null ? m.similarity >= TOPIC_FLOOR : (m.termOverlap ?? 1) >= 0.5
  if (!onTopic) return 'loosely_related'
  return m.comparison.some((c) => c.status === 'differs') ? 'different_details' : 'same_topic'
}

export const VERDICT_TONE: Record<VerdictLabel, Tone> = {
  false: 'danger', misleading: 'warning', mixed: 'warning', true: 'success', unproven: 'neutral', satire: 'ai', other: 'neutral',
}


/** A compared slot value in words ("—" → "not mentioned", yes/no → negated/not, "--MM-DD" → DD/MM). */
export function plainValue(slot: string, v: string, t: TFunction): string {
  if (v === '—') return t('pm.notMentioned')
  if (slot === 'negation') return v === 'yes' ? t('pm.val.negYes') : t('pm.val.negNo')
  if (slot === 'modality') return t(`pm.val.mod.${v}`)
  if (slot === 'date' && v.startsWith('--')) return v.slice(2).split('-').reverse().join('/')
  return v
}
