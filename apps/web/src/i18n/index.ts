import i18n from 'i18next'
import LanguageDetector from 'i18next-browser-languagedetector'
import { initReactI18next } from 'react-i18next'
import ar from './locales/ar.json'
import en from './locales/en.json'

export const LANGUAGES = ['en', 'ar'] as const
export type UiLanguage = (typeof LANGUAGES)[number]

function applyDirection(lng: string) {
  const base = lng.split('-')[0]
  document.documentElement.lang = base
  document.documentElement.dir = i18n.dir(base)
}

i18n.on('languageChanged', applyDirection)

void i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: { en: { translation: en }, ar: { translation: ar } },
    supportedLngs: LANGUAGES,
    nonExplicitSupportedLngs: true,
    fallbackLng: 'en',
    interpolation: { escapeValue: false },
    detection: { order: ['localStorage', 'navigator'], caches: ['localStorage'], lookupLocalStorage: 'ui-language' },
  })

applyDirection(i18n.resolvedLanguage ?? 'en')

export default i18n
