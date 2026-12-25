import type { LanguageCode } from './types'

const DEVANAGARI = /[\u0900-\u097f]/

const MR_MARKERS = [
  'आहे', 'आहेत', 'नाही', 'नाहीत', 'मध्ये', 'तक्रार', 'पाहिजे',
  'झाली', 'झाले', 'कुठे', 'काय', 'तालुका', 'रस्ता', 'पाणी', 'कचरा',
  'माझ्या', 'मला', 'तुमच्या', 'गळती', 'उचलला',
]

const HI_MARKERS = [
  'है', 'हैं', 'नहीं', 'में', 'और', 'रहा', 'रही', 'गया',
  'मेरा', 'मेरी', 'सड़क', 'पानी', 'शिकायत', 'कहाँ', 'क्या',
]

function countMarkers(text: string, markers: string[]): number {
  return markers.reduce((n, m) => n + (text.split(m).length - 1), 0)
}

/** Best-effort en/hi/mr detection, matching the backend intake heuristic. */
export function detectLang(text: string, hint?: LanguageCode | null): LanguageCode {
  const t = text || ''
  if (!DEVANAGARI.test(t)) {
    return hint === 'hi' || hint === 'mr' || hint === 'en' ? hint : 'en'
  }
  const mr = countMarkers(t, MR_MARKERS)
  const hi = countMarkers(t, HI_MARKERS)
  if (mr > hi) return 'mr'
  if (hi > mr) return 'hi'
  if (hint === 'hi' || hint === 'mr') return hint
  return 'mr'
}
