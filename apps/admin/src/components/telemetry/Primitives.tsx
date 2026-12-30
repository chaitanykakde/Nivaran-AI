import { useEffect, useRef, useState } from 'react'
import { animate, useReducedMotion } from 'framer-motion'
import { Workflow } from 'lucide-react'

export const stageLabels: Record<string, string> = {
  INTAKE: 'Intake', EMBEDDING: 'Embeddings', POLICY_SHIELD: 'Policy Shield', AGENT_1_PLANNER: 'Planner',
  PHOTO_PRECHECK: 'Photo pre-check', AGENT_2_JUDGE: 'Judge', STT: 'Voice transcription', TTS: 'Spoken replies',
  NOTICE_COLLECTOR: 'Notice collector', SLA_WATCHDOG: 'SLA watchdog',
}

/** Brand marks from Simple Icons (CC0). */
export const providers: Record<string, { name: string; color: string; path: string }> = {
  deepseek: { name: 'DeepSeek', color: '#4D6BFE', path: 'M23.748 4.651c-.254-.124-.364.113-.512.233-.051.04-.094.09-.137.137-.372.397-.806.657-1.373.626-.829-.046-1.537.214-2.163.848-.133-.782-.575-1.248-1.247-1.548-.352-.155-.708-.311-.955-.65-.172-.24-.219-.509-.305-.774-.055-.16-.11-.323-.293-.35-.2-.031-.278.136-.356.276-.313.572-.434 1.202-.422 1.84.027 1.436.633 2.58 1.838 3.393.137.094.172.187.129.323-.082.28-.18.553-.266.833-.055.179-.137.218-.328.14a5.5 5.5 0 0 1-1.737-1.179c-.857-.828-1.631-1.743-2.597-2.46a12 12 0 0 0-.689-.47c-.985-.957.13-1.743.387-1.836.27-.098.094-.433-.778-.428-.872.003-1.67.295-2.687.685a3 3 0 0 1-.465.136 9.6 9.6 0 0 0-2.883-.101c-1.885.21-3.39 1.1-4.497 2.622C.082 8.776-.231 10.854.152 13.02c.403 2.284 1.568 4.175 3.36 5.653 1.857 1.533 3.997 2.284 6.438 2.14 1.482-.085 3.132-.284 4.994-1.86.47.234.962.328 1.78.398.629.058 1.235-.031 1.705-.129.735-.155.684-.836.418-.961-2.155-1.004-1.682-.595-2.112-.926 1.095-1.295 2.768-3.598 3.284-6.733.05-.346.115-.834.108-1.114-.004-.171.035-.238.23-.257a4.2 4.2 0 0 0 1.545-.475c1.397-.763 1.96-2.016 2.093-3.517.02-.23-.004-.467-.247-.588M11.58 18.168c-2.088-1.642-3.101-2.183-3.52-2.16-.39.024-.32.472-.234.763.09.288.207.487.371.74.114.167.192.416-.113.603-.673.416-1.842-.14-1.897-.168-1.361-.801-2.5-1.86-3.301-3.306-.775-1.393-1.225-2.888-1.299-4.482-.02-.385.094-.522.477-.592a4.7 4.7 0 0 1 1.53-.038c2.131.311 3.946 1.264 5.467 2.774.868.86 1.525 1.887 2.202 2.89.72 1.066 1.494 2.082 2.48 2.915.348.291.626.513.892.677-.802.09-2.14.109-3.055-.615zm1.001-6.44a.306.306 0 0 1 .415-.287.3.3 0 0 1 .113.074.3.3 0 0 1 .086.214c0 .17-.136.307-.308.307a.303.303 0 0 1-.306-.307m3.11 1.596c-.2.081-.4.151-.591.16a1.25 1.25 0 0 1-.798-.254c-.274-.23-.47-.358-.551-.758a1.7 1.7 0 0 1 .015-.588c.07-.327-.007-.537-.238-.727-.188-.156-.426-.199-.689-.199a.6.6 0 0 1-.254-.078.253.253 0 0 1-.114-.358 1 1 0 0 1 .192-.21c.356-.202.767-.136 1.146.016.352.144.618.408 1.001.782.392.451.462.576.685.915.176.264.336.536.446.848.066.194-.02.353-.25.45' },
  gemini: { name: 'Google Gemini', color: '#8E75B2', path: 'M11.04 19.32Q12 21.51 12 24q0-2.49.93-4.68.96-2.19 2.58-3.81t3.81-2.55Q21.51 12 24 12q-2.49 0-4.68-.93a12.3 12.3 0 0 1-3.81-2.58 12.3 12.3 0 0 1-2.58-3.81Q12 2.49 12 0q0 2.49-.96 4.68-.93 2.19-2.55 3.81a12.3 12.3 0 0 1-3.81 2.58Q2.49 12 0 12q2.49 0 4.68.96 2.19.93 3.81 2.55t2.55 3.81' },
  deepgram: { name: 'Deepgram', color: 'currentColor', path: 'M0 21.326c3.731-.777 4.477-2.269 4.477-6.373V9.047c0-4.104-.746-5.596-4.477-6.373L.684.497c2.86.622 4.197.622 5.534.622 1.088 0 2.176-.124 3.233-.249 1.057-.124 2.114-.248 3.233-.248C19.119.622 24 5.409 24 12s-4.881 11.378-11.316 11.378c-1.119 0-2.176-.124-3.233-.248-1.057-.125-2.145-.249-3.233-.249-1.337 0-2.674 0-5.534.622zm12.684-.404c4.321 0 6.839-3.326 6.839-8.922s-2.518-8.922-6.839-8.922c-2.674 0-4.352 1.461-4.352 5.969v5.906c0 4.508 1.678 5.969 4.352 5.969' },
}

export function ProviderLogo({ provider, size = 20 }: { provider?: string; size?: number }) {
  const brand = provider ? providers[provider] : undefined
  if (!brand) return <Workflow size={size} strokeWidth={1.6} className="st-logo st-muted" aria-hidden/>
  return <svg className="st-logo" width={size} height={size} viewBox="0 0 24 24" fill={brand.color} role="img" aria-label={brand.name}><path d={brand.path}/></svg>
}

export function NumberTicker({ value, format }: { value: number | null; format: (n: number) => string }) {
  const [current, setCurrent] = useState(value ?? 0)
  const previous = useRef(value ?? 0)
  const reduced = useReducedMotion()
  useEffect(() => {
    if (value == null) return
    if (reduced) { previous.current = value; setCurrent(value); return }
    const animation = animate(previous.current, value, { duration: .35, onUpdate: next => {
      previous.current = next
      setCurrent(next)
    } })
    return () => animation.stop()
  }, [value, reduced])
  return <span>{value == null ? '—' : format(current)}</span>
}
