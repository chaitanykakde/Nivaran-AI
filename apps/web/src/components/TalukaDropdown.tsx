import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { useI18n } from '../i18n/useI18n'
import { useSpeech } from '../lib/useSpeech'
import { MicButton } from './MicButton'
import { CheckIcon, LocateIcon, PinIcon, SendIcon, SpinnerIcon } from './icons'

/**
 * Approximate centroids (lat, lng) of the Nanded-district talukas. Used only to
 * map a one-tap browser geolocation fix to the NEAREST taluka — no external
 * geocoding service is called.
 */
const TALUKA_CENTROIDS: { name: string; lat: number; lng: number }[] = [
  { name: 'Nanded', lat: 19.15, lng: 77.33 },
  { name: 'Ardhapur', lat: 19.22, lng: 77.43 },
  { name: 'Mudkhed', lat: 19.17, lng: 77.52 },
  { name: 'Bhokar', lat: 19.0, lng: 77.7 },
  { name: 'Biloli', lat: 18.78, lng: 77.72 },
  { name: 'Degloor', lat: 18.55, lng: 77.57 },
  { name: 'Kandhar', lat: 18.87, lng: 77.2 },
  { name: 'Loha', lat: 18.95, lng: 77.12 },
  { name: 'Naigaon', lat: 18.7, lng: 77.37 },
  { name: 'Hadgaon', lat: 19.5, lng: 77.65 },
  { name: 'Kinwat', lat: 19.62, lng: 78.2 },
  { name: 'Mahur', lat: 19.83, lng: 77.92 },
  { name: 'Dharmabad', lat: 18.9, lng: 77.85 },
  { name: 'Umri', lat: 19.27, lng: 77.67 },
  { name: 'Himayatnagar', lat: 19.42, lng: 77.87 },
  { name: 'Mukhed', lat: 18.7, lng: 77.37 },
]

/** All 16 talukas above belong to a single district. */
const DISTRICT = 'Nanded'

function nearestTaluka(lat: number, lng: number): string {
  let best = TALUKA_CENTROIDS[0]
  let bestD = Infinity
  for (const c of TALUKA_CENTROIDS) {
    const d = (c.lat - lat) ** 2 + (c.lng - lng) ** 2
    if (d < bestD) {
      bestD = d
      best = c
    }
  }
  return best.name
}

function joinSpeech(base: string, spoken: string): string {
  const b = base.trim()
  const s = spoken.trim()
  if (!b) return s
  if (!s) return b
  return `${b} ${s}`
}

type Mode = 'choose' | 'here' | 'manual'

/**
 * Interactive location step when taluka or the exact incident place is missing.
 * Opens with a two-tap context choice:
 *   • "I'm at the spot now" → geolocation → nearest taluka, then exact place.
 *   • "It's somewhere else" → taluka dropdown (if needed) + exact place.
 * Exact place (road, bus stand, apartment, area, block) is required by voice or text.
 */
export function LocationPanel({
  onSubmit,
  disabled,
  knownTaluka,
}: {
  onSubmit: (location: string) => void
  disabled?: boolean
  knownTaluka?: string | null
}) {
  const { t, setLang } = useI18n()
  const [mode, setMode] = useState<Mode>('choose')
  const [talukas, setTalukas] = useState<string[]>([])
  const [taluka, setTaluka] = useState(knownTaluka || '')
  const [place, setPlace] = useState('')
  const [loadingList, setLoadingList] = useState(true)
  const [locating, setLocating] = useState(false)
  const [locMsg, setLocMsg] = useState<string | null>(null)
  const [matched, setMatched] = useState(false)

  const placeBaseRef = useRef('')
  const placeSpeech = useSpeech({
    onInterim: (spoken, language) => {
      setLang(language)
      setPlace(joinSpeech(placeBaseRef.current, spoken))
    },
    onFinal: (spoken, language) => {
      setLang(language)
      const next = joinSpeech(placeBaseRef.current, spoken)
      setPlace(next)
    },
  })
  const onPlaceMic = () => {
    if (!placeSpeech.listening) placeBaseRef.current = place
    placeSpeech.toggle()
  }

  useEffect(() => {
    let alive = true
    api
      .getTalukas()
      .then((list) => alive && setTalukas(list))
      .catch(() => alive && setTalukas([]))
      .finally(() => alive && setLoadingList(false))
    return () => {
      alive = false
    }
  }, [])

  function locateNow() {
    if (!('geolocation' in navigator)) {
      setMode('manual')
      setLocMsg(t('locationDenied'))
      return
    }
    setMode('here')
    setLocating(true)
    setLocMsg(null)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setTaluka(nearestTaluka(pos.coords.latitude, pos.coords.longitude))
        setMatched(true)
        setLocating(false)
      },
      () => {
        setLocating(false)
        setMatched(false)
        setMode('manual')
        setLocMsg(t('locationDenied'))
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
    )
  }

  const submit = () => {
    const p = place.trim()
    if (!taluka || !p || disabled) return
    // Exact place is required: road, bus stand, apartment, area, or block.
    onSubmit(`${p}, ${taluka} taluka, ${DISTRICT} district`)
  }

  const inList = talukas.includes(taluka)

  const shell =
    'animate-fadeup space-y-3 rounded-2xl border border-brand-200 bg-brand-50/70 p-4 dark:border-brand-900/60 dark:bg-brand-950/30'

  // ---- Opening choice: at the spot vs somewhere else ----
  if (mode === 'choose') {
    return (
      <div className={shell}>
        <div className="flex items-center gap-2 text-sm font-semibold text-brand-800 dark:text-brand-200">
          <PinIcon width={16} height={16} />
          {t('locWhere')}
        </div>
        <div className="grid gap-2.5 sm:grid-cols-2">
          <ChoiceCard
            icon={<LocateIcon width={22} height={22} />}
            title={t('locHere')}
            hint={t('locHereHint')}
            disabled={disabled}
            onClick={locateNow}
          />
          <ChoiceCard
            icon={<PinIcon width={22} height={22} />}
            title={t('locElse')}
            hint={t('locElseHint')}
            disabled={disabled}
            onClick={() => setMode('manual')}
          />
        </div>
      </div>
    )
  }

  return (
    <div className={shell}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-brand-800 dark:text-brand-200">
          <PinIcon width={16} height={16} />
          {taluka ? t('exactPlaceLabel') : t('selectTaluka')}
        </div>
        <button
          type="button"
          onClick={() => {
            setMode('choose')
            setLocMsg(null)
          }}
          className="text-xs font-semibold text-slate-400 transition hover:text-brand-700 dark:hover:text-brand-300"
        >
          {t('changeLocation')}
        </button>
      </div>

      {mode === 'here' && locating && (
        <div className="flex items-center gap-2 rounded-xl bg-white px-3.5 py-3 text-sm font-medium text-brand-700 shadow-sm dark:bg-slate-900 dark:text-brand-300">
          <SpinnerIcon width={18} height={18} />
          {t('locating')}
        </div>
      )}

      {taluka && (
        <div className="flex animate-fadeup items-center gap-2 rounded-xl border border-brand-200 bg-white px-3.5 py-2.5 text-sm shadow-sm dark:border-brand-900 dark:bg-slate-900">
          <CheckIcon width={16} height={16} className="shrink-0 text-brand-600 dark:text-brand-300" />
          <span className="font-semibold text-slate-800 dark:text-slate-100">{taluka}</span>
          <span className="truncate text-xs text-slate-400">
            · {t('district')}: {DISTRICT}
          </span>
          {matched && (
            <span className="ml-auto shrink-0 text-xs font-medium text-brand-600 dark:text-brand-300">
              {t('locationMatched')}
            </span>
          )}
        </div>
      )}

      {/* Manual dropdown (fallback / "somewhere else") */}
      {mode === 'manual' && !knownTaluka && (
        <>
          {locMsg && (
            <p className="text-xs font-medium text-amber-700 dark:text-amber-400">{locMsg}</p>
          )}
          <select
            value={inList ? taluka : ''}
            disabled={disabled || loadingList}
            onChange={(e) => {
              setTaluka(e.target.value)
              setMatched(false)
            }}
            aria-label={t('selectTaluka')}
            className="input"
          >
            <option value="">{loadingList ? '…' : t('chooseTaluka')}</option>
            {talukas.map((tk) => (
              <option key={tk} value={tk}>
                {tk}
              </option>
            ))}
          </select>
        </>
      )}

      {/* Exact place — required landmark, by voice or text */}
      {taluka && (
        <div className="animate-fadeup space-y-1.5">
          <label className="text-xs font-semibold text-slate-600 dark:text-slate-300">
            {t('exactPlaceLabel')}
          </label>
          <div className="flex items-end gap-2">
            {placeSpeech.supported && (
              <MicButton
                size="sm"
                listening={placeSpeech.listening}
                level={placeSpeech.level}
                disabled={disabled || placeSpeech.processing}
                onClick={onPlaceMic}
              />
            )}
            <input
              value={place}
              disabled={disabled}
              onChange={(e) => setPlace(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && submit()}
              placeholder={t('exactPlacePh')}
              aria-label={t('exactPlaceLabel')}
              className={`input flex-1 transition duration-200 ${
                placeSpeech.listening ? 'border-brand-500 shadow-glow ring-2 ring-brand-500/25' : ''
              }`}
            />
          </div>
        </div>
      )}

      {(taluka || mode === 'manual') && (
        <button
          type="button"
          disabled={disabled || !taluka || !place.trim()}
          onClick={submit}
          className="btn-primary w-full gap-2"
        >
          <SendIcon width={18} height={18} />
          {t('send')}
        </button>
      )}
    </div>
  )
}

function ChoiceCard({
  icon,
  title,
  hint,
  onClick,
  disabled,
}: {
  icon: React.ReactNode
  title: string
  hint: string
  onClick: () => void
  disabled?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="group flex items-center gap-3 rounded-xl border border-brand-200 bg-white p-3.5 text-left shadow-sm transition-all hover:-translate-y-0.5 hover:border-brand-400 hover:shadow-soft active:translate-y-0 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-60 dark:border-brand-900 dark:bg-slate-900 dark:hover:border-brand-700"
    >
      <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-brand-100 text-brand-700 transition-colors group-hover:bg-brand-600 group-hover:text-white dark:bg-brand-950/60 dark:text-brand-300">
        {icon}
      </span>
      <span className="min-w-0">
        <span className="block text-sm font-bold text-slate-900 dark:text-white">{title}</span>
        <span className="block text-xs text-slate-500 dark:text-slate-400">{hint}</span>
      </span>
    </button>
  )
}
