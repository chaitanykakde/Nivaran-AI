import { useEffect, useState } from 'react'
import { API_BASE } from '../lib/config'

/** Street address for a case that has only a GPS pin. Looked up on view, not stored. */
export default function PinAddress({ path, token }: { path: string; token: string }) {
  const [address, setAddress] = useState<string | null>(null)
  useEffect(() => {
    let active = true
    setAddress(null)
    fetch(`${API_BASE}/api/officer${path}`, { headers: { Authorization: `Bearer ${token}` } })
      .then((response) => (response.ok ? response.json() : null))
      .then((value: { address?: string | null } | null) => {
        if (active) setAddress(value?.address ?? null)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [path, token])
  if (!address) return null
  return (
    <span>
      {address} <small>(near the GPS pin · <span translate="no">Google Maps</span>)</small>{' '}
    </span>
  )
}
