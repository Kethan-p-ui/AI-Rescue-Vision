import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  Bell,
  Camera,
  Check,
  Copy,
  Cpu,
  ExternalLink,
  MapPin,
  Maximize2,
  Radio,
  Users,
} from 'lucide-react'
import { api, apiUrl, media, fmtTime } from '../services/api'
import { useApp } from '../services/context'
import { Stat, Page, LocBadge, AlertPill, StatusPill, Pill, ImageModal, SceneAnalysis } from '../components/ui'

export default function Dashboard() {
  const { tick } = useApp()
  const [st, setSt] = useState(null)
  const [stats, setStats] = useState(null)
  const [health, setHealth] = useState(null)
  const [err, setErr] = useState('')
  const [copied, setCopied] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)

  useEffect(() => {
    const load = () =>
      Promise.all([api('/detection/status'), api('/stats'), fetch(apiUrl('/api/health')).then((r) => r.json())])
        .then(([a, b, c]) => {
          setSt(a)
          setStats(b)
          setHealth(c)
          setErr('')
        })
        .catch((e) => setErr(e.message))
    load()
    const id = setInterval(load, 1500)
    return () => clearInterval(id)
  }, [tick])

  const running = st && ['running', 'paused'].includes(st.state)
  const latest = stats?.latest
  const loc = stats?.latest_with_location

  const copyCoords = () => {
    if (!loc) return
    navigator.clipboard?.writeText(`${loc.latitude.toFixed(6)}, ${loc.longitude.toFixed(6)}`)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  return (
    <Page
      title="Operations Dashboard"
      subtitle="Real-time telemetry, camera feed state, and latest rescue alerts"
      actions={
        <Link to="/live" className="btn btn-green">
          <Radio className="h-3.5 w-3.5" /> Open Live Console
        </Link>
      }
    >
      {err && (
        <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
          {err}
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        <Stat label="Persons visible" value={st?.persons_visible ?? 0} tone={st?.persons_visible ? 'red' : undefined} icon={Users} />
        <Stat label="Unique tracked" value={st?.unique_tracked ?? 0} sub="Session tracker IDs" tone="blue" icon={Users} />
        <Stat
          label="Latest confidence"
          value={latest ? `${latest.confidence_pct.toFixed(1)}%` : '—'}
          sub="Per-detection score"
          tone="green"
          icon={Activity}
        />
        <Stat label="Detection events" value={stats?.events_total ?? 0} icon={Camera} />
        <Stat
          label="Alerts delivered"
          value={stats?.alerts_delivered ?? 0}
          sub={`${stats?.alerts_accepted ?? 0} accepted · ${stats?.alerts_simulated ?? 0} sim · ${stats?.alerts_failed ?? 0} fail`}
          tone="green"
          icon={Bell}
        />
        <Stat
          label="Inference rate"
          value={st?.fps ? `${st.fps} FPS` : '—'}
          sub={st?.inference_ms ? `${st.inference_ms} ms${st.tiled ? ' · tiled' : ''}` : 'Standby'}
          tone="blue"
          icon={Cpu}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="panel overflow-hidden lg:col-span-8">
          <div className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-2.5">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-800">
              <span>Live Camera Preview</span>
              {st?.state && (
                <Pill color={st.state === 'running' ? '#059669' : st.state === 'paused' ? '#d97706' : '#64748b'}>
                  {st.state.toUpperCase()}
                </Pill>
              )}
            </div>
            <Link to="/live" className="text-xs font-semibold text-blue-600 hover:text-blue-700 hover:underline">
              Open Controls
            </Link>
          </div>
          <div className="bg-white">
            {running ? (
              <div className="bg-slate-950">
                <img src={media('/api/detection/stream')} className="aspect-video w-full object-contain" alt="Live camera preview" />
              </div>
            ) : (
              <div className="flex aspect-video flex-col items-center justify-center gap-2 bg-slate-50/70 px-4 text-center">
                <Camera className="h-8 w-8 text-slate-400" />
                <div className="text-xs font-medium text-slate-600">
                  Stream is currently <span className="font-mono font-semibold text-slate-900">{st?.state || 'stopped'}</span>
                </div>
                <Link to="/live" className="btn mt-1">
                  Start detection in Live Console
                </Link>
              </div>
            )}
          </div>
        </div>

        <div className="panel flex flex-col justify-between p-4 lg:col-span-4">
          <div className="space-y-3">
            <div className="border-b border-slate-200 pb-2 text-xs font-bold uppercase tracking-wider text-slate-700">
              System Diagnostics
            </div>

            <div className="space-y-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-medium text-slate-600">YOLO Model</span>
                <div className="text-right">
                  <Pill color={health?.model?.status === 'ready' ? '#059669' : '#dc2626'}>
                    {health?.model?.status || 'checking'}
                  </Pill>
                  {health?.model?.device && (
                    <div className="mt-0.5 font-mono text-[11px] font-medium text-blue-700">{health.model.device}</div>
                  )}
                </div>
              </div>
              {health?.model?.message && (
                <div className="rounded border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] font-medium text-amber-800">
                  {health.model.message}
                </div>
              )}

              <div className="flex items-center justify-between border-t border-slate-100 pt-2.5">
                <span className="font-medium text-slate-600">Camera Source</span>
                <span className="font-mono font-semibold text-slate-900">{st?.camera_status || 'disconnected'}</span>
              </div>
              {st?.error && <div className="text-[11px] font-medium text-red-600">{st.error}</div>}

              <div className="flex items-center justify-between border-t border-slate-100 pt-2.5">
                <span className="font-medium text-slate-600">Location Fix</span>
                <Pill color={st?.gps?.available ? '#059669' : '#d97706'}>
                  {st?.gps?.label || 'Checking'}
                </Pill>
              </div>
              {st?.gps?.client_state === 'denied' && (
                <div className="text-[11px] font-medium text-amber-700">Browser geolocation permission denied.</div>
              )}

              <div className="flex items-center justify-between border-t border-slate-100 pt-2.5">
                <span className="font-medium text-slate-600">Operational Mode</span>
                <span className="font-mono font-semibold uppercase text-violet-700">{st?.mode || 'demo'}</span>
              </div>

              <div className="flex items-center justify-between border-t border-slate-100 pt-2.5">
                <span className="font-medium text-slate-600">Alert Queue</span>
                <span className="font-mono font-medium text-slate-800">
                  {stats?.alerts_pending ?? 0} pending · <span className="text-red-600">{stats?.alerts_failed ?? 0} failed</span>
                </span>
              </div>
            </div>
          </div>

          <div className="mt-4 border-t border-slate-100 pt-3 text-[11px] text-slate-500">
            Confidence scores reflect per-frame model output, not overall evaluation accuracy.
          </div>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="card space-y-3">
          <div className="flex items-center justify-between border-b border-slate-200 pb-2">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-700">Most Recent Detection</span>
            <Link to="/history" className="text-xs font-semibold text-blue-600 hover:underline">
              View history
            </Link>
          </div>
          {latest ? (
            <div className="flex flex-col gap-4 sm:flex-row">
              {latest.image_url && (
                <button
                  type="button"
                  onClick={() => setModalOpen(true)}
                  className="group relative shrink-0 overflow-hidden rounded-md border border-slate-200 bg-slate-950"
                >
                  <img src={media(latest.image_url)} className="h-32 w-48 object-cover" alt={latest.detection_id} />
                  <span className="absolute bottom-1.5 right-1.5 rounded bg-white/90 p-1 text-slate-900 opacity-0 shadow transition-opacity group-hover:opacity-100">
                    <Maximize2 className="h-3.5 w-3.5" />
                  </span>
                </button>
              )}
              <div className="min-w-0 flex-1 space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-sm font-bold text-slate-900">{latest.detection_id}</span>
                  <StatusPill status={latest.verification_status} />
                </div>
                <div className="font-mono text-slate-500">{fmtTime(latest.detected_at)}</div>
                <div className="text-slate-700">
                  {latest.person_count} person(s) ·{' '}
                  <span className="font-mono font-bold text-emerald-700">{latest.confidence_pct.toFixed(1)}%</span> ·{' '}
                  <span className="text-slate-600">{latest.camera_source}</span>
                </div>
                <div>
                  <AlertPill status={latest.alert_status} />
                </div>
              </div>
            </div>
          ) : (
            <div className="py-6 text-center text-xs text-slate-400">No detections recorded yet.</div>
          )}
          {latest && <SceneAnalysis detectionId={latest.detection_id} initialSummary={latest.ai_summary} initialAt={latest.ai_analyzed_at} />}
        </div>

        <div className="card space-y-3">
          <div className="flex items-center justify-between border-b border-slate-200 pb-2">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-700">Latest Detection Coordinates</span>
            <Link to="/map" className="text-xs font-semibold text-blue-600 hover:underline">
              Open Rescue Map
            </Link>
          </div>
          {loc ? (
            <div className="space-y-2.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <LocBadge type={loc.location_type} />
                <span className="font-mono text-[11px] font-semibold text-slate-500">{loc.detection_id}</span>
              </div>
              <div className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 px-3 py-2">
                <div className="flex items-center gap-2 font-mono text-sm font-semibold text-blue-800 tabular-nums">
                  <MapPin className="h-3.5 w-3.5 text-blue-600" />
                  <span>
                    {loc.latitude.toFixed(6)}, {loc.longitude.toFixed(6)}
                  </span>
                  {loc.location_accuracy && (
                    <span className="text-xs font-normal text-slate-500">(±{Math.round(loc.location_accuracy)} m)</span>
                  )}
                </div>
                <button type="button" onClick={copyCoords} className="btn px-2 py-1 text-[11px]">
                  {copied ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
              </div>
              {loc.location_name && <div className="font-medium text-slate-700">{loc.location_name}</div>}
              <div className="flex flex-wrap gap-2 pt-1">
                <a className="btn btn-green" href={loc.maps_link} target="_blank" rel="noreferrer">
                  <ExternalLink className="h-3.5 w-3.5" /> Google Maps
                </a>
                <a className="btn" href={loc.directions_link} target="_blank" rel="noreferrer">
                  Directions
                </a>
              </div>
            </div>
          ) : (
            <div className="py-6 text-center text-xs text-slate-400">No detections with valid coordinates yet.</div>
          )}
        </div>
      </div>

      <ImageModal
        open={modalOpen}
        detectionId={latest?.detection_id}
        imageUrl={latest?.image_url}
        onClose={() => setModalOpen(false)}
      />
    </Page>
  )
}
