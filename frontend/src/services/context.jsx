import { createContext, useContext, useEffect, useRef, useState, useCallback } from 'react'
import { AlertCircle, BellRing, Info, X } from 'lucide-react'
import { api, getAuth, openSocket } from './api'

const Ctx = createContext(null)
export const useApp = () => useContext(Ctx)

function beep() {
  try {
    const ac = new (window.AudioContext || window.webkitAudioContext)()
    const o = ac.createOscillator(), g = ac.createGain()
    o.type = 'sine'; o.frequency.value = 880; g.gain.value = 0.08
    o.connect(g); g.connect(ac.destination); o.start(); o.stop(ac.currentTime + 0.3)
  } catch { /* autoplay blocked */ }
}

export function AppProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const [settings, setSettings] = useState(null)
  const [live, setLive] = useState(null)
  const [warnings, setWarnings] = useState([])
  const [sound, setSound] = useState(localStorage.getItem('arv_sound') === '1')
  const [shareLoc, setShareLoc] = useState(localStorage.getItem('arv_share') === '1')
  const [gpsState, setGpsState] = useState('unknown')
  const [tick, setTick] = useState(0)
  const soundRef = useRef(sound)
  soundRef.current = sound
  const auth = getAuth()
  const isAdmin = auth?.role === 'admin'

  const loadSettings = useCallback(async () => {
    const r = await api('/settings')
    setSettings(r.settings); setLive(r.live); setWarnings(r.warnings)
  }, [])

  const toast = useCallback((text, kind = 'info') => {
    const id = Math.random()
    setToasts((t) => [...t, { id, text, kind }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 6500)
  }, [])

  const dismissToast = useCallback((id) => {
    setToasts((t) => t.filter((x) => x.id !== id))
  }, [])

  useEffect(() => {
    if (!auth) return
    loadSettings().catch(() => {})
    return openSocket((m) => {
      setTick((n) => n + 1)
      if (m.type === 'detection') {
        toast(`${m.detection_id}: ${m.person_count} person(s) detected at ${m.confidence_pct}% confidence` + (m.has_location ? '' : ' (location unavailable)'), 'alert')
        if (soundRef.current) beep()
      }
    })
  }, []) // eslint-disable-line

  // Browser geolocation -> backend. This is the CAMERA/OPERATOR position, not the detected person's.
  useEffect(() => {
    localStorage.setItem('arv_share', shareLoc ? '1' : '0')
    if (!shareLoc || !auth) return
    if (!navigator.geolocation) {
      setGpsState('unavailable')
      api('/location/status', { method: 'POST', body: { state: 'unavailable' } }).catch(() => {})
      return
    }
    const id = navigator.geolocation.watchPosition(
      (p) => {
        setGpsState('granted')
        api('/location', { method: 'POST', body: { latitude: p.coords.latitude, longitude: p.coords.longitude, accuracy: p.coords.accuracy, source: 'browser' } }).catch(() => {})
      },
      (e) => {
        const s = e.code === 1 ? 'denied' : 'unavailable'
        setGpsState(s)
        api('/location/status', { method: 'POST', body: { state: s } }).catch(() => {})
      },
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 }
    )
    return () => navigator.geolocation.clearWatch(id)
  }, [shareLoc]) // eslint-disable-line

  useEffect(() => localStorage.setItem('arv_sound', sound ? '1' : '0'), [sound])

  return (
    <Ctx.Provider value={{ settings, live, warnings, loadSettings, toast, sound, setSound, shareLoc, setShareLoc, gpsState, tick, isAdmin, auth }}>
      {children}
      <div className="fixed bottom-4 right-4 z-[2000] w-80 space-y-2">
        {toasts.map((t) => {
          const Icon = t.kind === 'alert' ? BellRing : t.kind === 'error' ? AlertCircle : Info
          const cls =
            t.kind === 'alert'
              ? 'border-red-300 bg-white text-red-900'
              : t.kind === 'error'
                ? 'border-red-300 bg-white text-red-800'
                : 'border-slate-200 bg-white text-slate-800'
          const iconCls = t.kind === 'alert' || t.kind === 'error' ? 'text-red-600' : 'text-emerald-600'
          return (
            <div key={t.id} className={`flex items-start gap-2.5 rounded-lg border px-3.5 py-3 text-xs shadow-lg ${cls}`}>
              <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${iconCls}`} />
              <div className="flex-1 font-medium leading-relaxed">{t.text}</div>
              <button type="button" onClick={() => dismissToast(t.id)} className="text-slate-400 hover:text-slate-700" aria-label="Dismiss">
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )
        })}
      </div>
    </Ctx.Provider>
  )
}
