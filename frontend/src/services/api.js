// All backend access goes through here. Secrets (Twilio etc.) never reach the browser.
const KEY = 'arv_token'
const API_KEY = 'arv_api_base'
export const getApiBase = () => (localStorage.getItem(API_KEY) || import.meta.env.VITE_API_BASE || '').replace(/\/$/, '')
export const setApiBase = (url) => {
  const clean = (url || '').trim().replace(/\/$/, '')
  if (clean) localStorage.setItem(API_KEY, clean)
  else localStorage.removeItem(API_KEY)
}
export const apiUrl = (path) => `${getApiBase()}${path}`
export const getAuth = () => { try { return JSON.parse(localStorage.getItem(KEY)) } catch { return null } }
export const setAuth = (a) => (a ? localStorage.setItem(KEY, JSON.stringify(a)) : localStorage.removeItem(KEY))
export const token = () => getAuth()?.token || ''

// <img>/<video>/MJPEG tags cannot send headers, so media URLs carry the (short-lived) token as a query parameter.
export const media = (url, extra = '') => (url ? `${getApiBase()}${url}${url.includes('?') ? '&' : '?'}token=${token()}${extra}` : null)

export async function api(path, { method = 'GET', body, form } = {}) {
  const headers = { Authorization: `Bearer ${token()}` }
  let payload
  if (form) payload = form
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body) }
  const r = await fetch(`${getApiBase()}/api${path}`, { method, headers, body: payload })
  if (r.status === 401) { setAuth(null); window.location.href = '/login'; throw new Error('Session expired') }
  const text = await r.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = text }
  if (!r.ok) {
    const d = data?.detail
    throw new Error(typeof d === 'string' ? d : Array.isArray(d) ? d.map((e) => e.msg).join('; ') : `HTTP ${r.status}`)
  }
  return data
}

export async function downloadWithAuth(path, filename) {
  const r = await fetch(`${getApiBase()}/api${path}`, { headers: { Authorization: `Bearer ${token()}` } })
  if (!r.ok) throw new Error('Download failed')
  const url = URL.createObjectURL(await r.blob())
  const a = Object.assign(document.createElement('a'), { href: url, download: filename })
  a.click(); URL.revokeObjectURL(url)
}

export function openSocket(onMessage) {
  const apiBase = getApiBase()
  const base = apiBase ? new URL(apiBase) : location
  const proto = base.protocol === 'https:' ? 'wss' : 'ws'
  let ws, closed = false, timer
  const connect = () => {
    ws = new WebSocket(`${proto}://${base.host}/ws?token=${token()}`)
    ws.onmessage = (e) => { try { onMessage(JSON.parse(e.data)) } catch { /* ignore */ } }
    ws.onclose = () => { if (!closed) timer = setTimeout(connect, 2000) }
  }
  connect()
  return () => { closed = true; clearTimeout(timer); ws?.close() }
}

export const fmtTime = (iso) => (iso ? new Date(iso).toLocaleString() : '—')
export const LOC_TYPES = {
  camera_location: 'Camera location', drone_location: 'Drone location', estimated_person: 'Estimated person location',
  simulated: 'SIMULATED location', unavailable: 'Location unavailable',
}
export const STATUS_COLORS = { unverified: '#dc2626', in_progress: '#d97706', rescued: '#059669', false_alarm: '#475569' }
export const STATUS_LABELS = { unverified: 'Unverified', in_progress: 'Rescue in progress', rescued: 'Rescued (verified)', false_alarm: 'False alarm' }
