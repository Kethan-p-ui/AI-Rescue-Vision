import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Crosshair, Eye, EyeOff, Lock, Server, ShieldCheck } from 'lucide-react'
import { apiUrl, getApiBase, setApiBase, setAuth } from '../services/api'

export default function Login() {
  const [u, setU] = useState('admin')
  const [p, setP] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [showBackend, setShowBackend] = useState(false)
  const [backendUrl, setBackendUrl] = useState(getApiBase())
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const nav = useNavigate()

  const submit = async (e) => {
    e?.preventDefault()
    setErr('')
    setApiBase(backendUrl)
    setBusy(true)
    try {
      const r = await fetch(apiUrl('/api/auth/login'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: u, password: p }),
      })
      const ct = r.headers.get('content-type') || ''
      if (!ct.includes('application/json')) {
        setShowBackend(true)
        setErr('Backend API unavailable — enter your FastAPI backend / tunnel URL below or set VITE_API_BASE in Vercel.')
        return
      }
      const d = await r.json().catch(() => ({}))
      if (!r.ok) {
        setErr(d.detail || 'Authentication failed')
        return
      }
      setAuth(d)
      nav('/')
    } catch {
      setShowBackend(true)
      setErr('Unable to reach backend server — verify FastAPI is running and configure the Backend URL below.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-white p-4">
      <div className="grid w-full max-w-3xl overflow-hidden rounded-lg border border-slate-200 bg-white shadow-xl md:grid-cols-5">
        <div className="flex flex-col justify-between border-b border-slate-200 bg-slate-50/70 p-6 md:col-span-2 md:border-b-0 md:border-r">
          <div>
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-md border border-emerald-200 bg-emerald-50 text-emerald-700">
                <Crosshair className="h-4 w-4" />
              </div>
              <span className="text-sm font-bold text-slate-900">AI Rescue Vision</span>
            </div>
            <h1 className="mt-5 text-base font-bold text-slate-900">
              Search &amp; Rescue Human Detection Console
            </h1>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">
              YOLOv8 person-class inference with ByteTrack tracking, evidence capture, GPS mapping, and operator alert dispatch.
            </p>
          </div>
          <div className="mt-6 flex items-start gap-2 rounded-md border border-emerald-200 bg-white p-3 text-[11px] leading-relaxed text-slate-600">
            <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
            <span>
              Academic decision-support prototype. Every automated detection must be verified by an authorized operator.
            </span>
          </div>
        </div>

        <form onSubmit={submit} className="space-y-4 bg-white p-6 md:col-span-3 md:p-8">
          <div>
            <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-blue-700">
              <Lock className="h-3.5 w-3.5" /> Operator Sign In
            </div>
            <p className="mt-1 text-xs text-slate-500">Enter your credentials to access live streams and alert controls.</p>
          </div>

          <label className="block text-xs">
            <span className="mb-1.5 block font-semibold text-slate-700">Username</span>
            <input
              className="input"
              autoComplete="username"
              placeholder="admin"
              value={u}
              onChange={(e) => setU(e.target.value)}
            />
          </label>

          <label className="block text-xs">
            <span className="mb-1.5 block font-semibold text-slate-700">Password</span>
            <div className="relative">
              <input
                className="input pr-9"
                type={showPw ? 'text' : 'password'}
                autoComplete="current-password"
                placeholder="Enter password"
                value={p}
                onChange={(e) => setP(e.target.value)}
              />
              <button
                type="button"
                onClick={() => setShowPw(!showPw)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                aria-label={showPw ? 'Hide password' : 'Show password'}
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </label>

          <div>
            <button
              type="button"
              onClick={() => setShowBackend(!showBackend)}
              className="inline-flex items-center gap-1.5 text-[11px] font-medium text-blue-700 hover:underline"
            >
              <Server className="h-3 w-3" />
              {showBackend ? 'Hide backend URL settings' : 'Connect to remote/tunneled backend URL'}
            </button>
            {showBackend && (
              <div className="mt-2 rounded-md border border-slate-200 bg-slate-50 p-3">
                <label className="block text-xs">
                  <span className="mb-1 block font-semibold text-slate-700">Backend API Base URL</span>
                  <input
                    className="input font-mono text-xs"
                    placeholder="https://your-tunnel-or-server.example.com"
                    value={backendUrl}
                    onChange={(e) => setBackendUrl(e.target.value)}
                  />
                  <span className="mt-1 block text-[11px] text-slate-500">
                    Leave blank when running locally on port 8000. When using Vercel, paste your HTTPS FastAPI tunnel/server URL.
                  </span>
                </label>
              </div>
            )}
          </div>

          {err && (
            <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
              {err}
            </div>
          )}

          <button type="submit" disabled={busy || !u || !p} className="btn btn-green w-full py-2 text-xs font-semibold">
            {busy ? 'Signing in...' : 'Sign in to console'}
          </button>
        </form>
      </div>
    </div>
  )
}
