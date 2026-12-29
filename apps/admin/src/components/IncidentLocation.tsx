import { useEffect, useState } from 'react'
import { ArrowUpRight, MapPin, Navigation } from 'lucide-react'
import { API_BASE } from '../lib/config'

type Site = { address?: string; nearby_landmark?: string; latitude?: number; longitude?: number }

function savedPin(site?: Site) {
  const lat = site?.latitude
  const lng = site?.longitude
  if (lat == null || lng == null || !Number.isFinite(lat) || !Number.isFinite(lng) ||
      Math.abs(lat) > 90 || Math.abs(lng) > 180) return null
  return { lat, lng }
}

function coordinatePreview({ lat, lng }: NonNullable<ReturnType<typeof savedPin>>) {
  const bounds = [Math.max(-180, lng - .006), Math.max(-85, lat - .004),
    Math.min(180, lng + .006), Math.min(85, lat + .004)]
  if (Math.abs(lat) > 85) return null
  const query = new URLSearchParams({ bbox: bounds.join(','), layer: 'mapnik', marker: `${lat},${lng}` })
  return 'https://www.openstreetmap.org/export/embed.html?' + query
}

export default function IncidentLocation({ site, protectedCase, pinLookup }: {
  site?: Site; protectedCase?: boolean; pinLookup?: { path: string; token: string }
}) {
  const pin = protectedCase ? null : savedPin(site)
  const savedAddress = site?.address?.trim()
  const address = protectedCase || /^GPS pin\s*\(/i.test(savedAddress ?? '') ? '' : savedAddress
  const landmark = protectedCase ? '' : site?.nearby_landmark?.trim()
  const lookupPath = pin && !address ? pinLookup?.path : undefined
  const token = pinLookup?.token
  const [lookup, setLookup] = useState<{ path: string; token: string; address: string }>()
  useEffect(() => {
    if (!lookupPath || !token) return
    const controller = new AbortController()
    fetch(`${API_BASE}/api/officer${lookupPath}`, {
      headers: { Authorization: `Bearer ${token}` }, signal: controller.signal,
    }).then(response => response.ok ? response.json() : null)
      .then((result: { address?: string | null } | null) => {
        if (!controller.signal.aborted && result?.address)
          setLookup({ path: lookupPath, token, address: result.address })
      }).catch(() => {})
    return () => controller.abort()
  }, [lookupPath, token])
  const suggested = lookup && lookup.path === lookupPath && lookup.token === token ? lookup.address : ''
  const destination = address || (pin ? `${pin.lat},${pin.lng}`
    : landmark ? `${landmark}, Nanded district, Maharashtra` : '')
  const query = encodeURIComponent(destination)
  const key = import.meta.env.VITE_GOOGLE_MAPS_EMBED_KEY as string | undefined
  const map = !destination ? null : key
    ? `https://www.google.com/maps/embed/v1/place?key=${encodeURIComponent(key)}&q=${query}`
    : pin ? coordinatePreview(pin) : null
  const source = address ? (key || !pin ? 'Saved address' : 'Saved address and GPS pin')
    : pin ? 'Citizen’s saved GPS pin' : landmark ? 'Landmark search' : null

  return <section className="desk-site" aria-label="Work location">
    <header className="desk-site-heading">
      <span className="desk-site-icon"><MapPin size={19} aria-hidden="true" /></span>
      <div><h3>Work location</h3>
        <p>{protectedCase ? 'Location is restricted for this case.' : address || suggested ||
          landmark || (pin ? 'Citizen’s saved map pin' : 'No address or map pin was supplied.')}</p>
        {suggested && <small>Address near the GPS pin · Google Maps</small>}
        {!suggested && landmark && address && address !== landmark && <small>Near {landmark}</small>}
      </div>
    </header>
    {map && <div className="desk-site-map">
      <iframe title={key ? 'Work location on Google Maps' : 'Saved GPS pin on OpenStreetMap'}
        src={map} loading="lazy" referrerPolicy={key ? 'strict-origin-when-cross-origin' : 'no-referrer'} allowFullScreen />
    </div>}
    {destination && <footer className="desk-site-footer">
      <small>{map && !key ? 'Map marker: saved GPS pin' : source}</small>
      <div className="desk-actions">
        <a className="desk-button" href={`https://www.google.com/maps/search/?api=1&query=${query}`} target="_blank" rel="noreferrer">
          Open map <ArrowUpRight size={14} />
        </a>
        <a className="desk-button desk-site-directions" href={`https://www.google.com/maps/dir/?api=1&destination=${query}`} target="_blank" rel="noreferrer">
          <Navigation size={14} /> Directions
        </a>
      </div>
    </footer>}
  </section>
}
