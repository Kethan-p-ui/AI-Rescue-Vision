import { useEffect, useState } from 'react'
import { Camera, Pause, Play, RefreshCw, Square, Video } from 'lucide-react'
import { api, media } from '../services/api'
import { useApp } from '../services/context'
import { Page, Stat, Toggle, LocBadge, Pill } from '../components/ui'

export default function Live() {
  const { settings, loadSettings, toast, shareLoc, setShareLoc, gpsState, isAdmin, tick } = useApp()
  const [st, setSt] = useState(null)
  const [source, setSource] = useState('webcam')
  const [cams, setCams] = useState([])
  const [cam, setCam] = useState(0)
  const [url, setUrl] = useState('')
  const [thr, setThr] = useState(60)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (settings) {
      setCam(settings.camera_index)
      setUrl(settings.stream_url || '')
      setThr(Math.round(settings.confidence_threshold * 100))
    }
  }, [settings])

  useEffect(() => {
    const load = () => api('/detection/status').then(setSt).catch(() => {})
    load()
    const id = setInterval(load, 1000)
    return () => clearInterval(id)
  }, [tick])

  const act = async (fn, okMsg) => {
    setBusy(true)
    try {
      await fn()
      okMsg && toast(okMsg)
    } catch (e) {
      toast(e.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const state = st?.state || 'stopped'
  const active = ['running', 'paused', 'starting'].includes(state)
  const saveSetting = (patch) => api('/settings', { method: 'PUT', body: patch }).then(loadSettings)

  return (
    <Page
      title="Live Detection Console"
      subtitle="Real-time person detection, ByteTrack confirmation, and snapshot capture"
      actions={
        <Pill color={state === 'running' ? '#059669' : state === 'paused' ? '#d97706' : state === 'error' ? '#dc2626' : '#64748b'}>
          {state.toUpperCase()}
        </Pill>
      }
    >
      <div className="grid gap-4 xl:grid-cols-12">
        <div className="space-y-3 xl:col-span-8">
          <div className="panel overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-4 py-2 font-mono text-[11px] font-medium text-slate-600">
              <span>SRC: {source === 'webcam' ? `WEBCAM #${cam}` : url || 'RTSP/HTTP'}</span>
              <span className="text-blue-700">
                {st?.fps ?? 0} FPS · {st?.inference_ms ? `${st.inference_ms} ms` : '—'} · THR {thr}%
              </span>
            </div>

            <div className="relative bg-white">
              {active ? (
                <div className="bg-slate-950">
                  <img src={media('/api/detection/stream')} className="aspect-video w-full object-contain" alt="Live detection stream" />
                </div>
              ) : (
                <div className="flex aspect-video flex-col items-center justify-center gap-2 bg-slate-50/70 px-6 text-center">
                  <Video className="h-9 w-9 text-slate-400" />
                  {state === 'error' ? (
                    <span className="max-w-md text-xs font-medium text-red-600">{st?.error}</span>
                  ) : (
                    <span className="text-xs text-slate-500">Select a camera or stream source and click Start Detection.</span>
                  )}
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-white px-4 py-3">
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn btn-green"
                  disabled={busy || active}
                  onClick={() =>
                    act(() =>
                      api('/detection/start', {
                        method: 'POST',
                        body: source === 'webcam' ? { source, camera_index: Number(cam) } : { source, stream_url: url },
                      })
                    )
                  }
                >
                  <Play className="h-3.5 w-3.5" /> Start Detection
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={state !== 'running'}
                  onClick={() => act(() => api('/detection/pause', { method: 'POST' }))}
                >
                  <Pause className="h-3.5 w-3.5" /> Pause
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={state !== 'paused'}
                  onClick={() => act(() => api('/detection/resume', { method: 'POST' }))}
                >
                  <Play className="h-3.5 w-3.5" /> Resume
                </button>
                <button
                  type="button"
                  className="btn btn-red"
                  disabled={!active && state !== 'error'}
                  onClick={() => act(() => api('/detection/stop', { method: 'POST' }))}
                >
                  <Square className="h-3.5 w-3.5" /> Stop
                </button>
              </div>
              <button
                type="button"
                className="btn"
                disabled={state !== 'running' || !st?.persons_visible}
                onClick={() =>
                  act(async () => {
                    const r = await api('/detection/capture', { method: 'POST' })
                    toast(`Captured ${r.detection_id}`)
                  })
                }
              >
                <Camera className="h-3.5 w-3.5" /> Capture Snapshot
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label="Persons visible" value={st?.persons_visible ?? 0} tone={st?.persons_visible ? 'red' : undefined} />
            <Stat label="Unique tracked" value={st?.unique_tracked ?? 0} tone="blue" />
            <Stat label="Frame rate" value={st?.fps ? `${st.fps} FPS` : '—'} tone="green" />
            <Stat label="Inference time" value={st?.inference_ms ? `${st.inference_ms} ms` : '—'} />
          </div>
        </div>

        <div className="space-y-4 xl:col-span-4">
          <div className="card space-y-3">
            <div className="border-b border-slate-200 pb-2 text-xs font-bold uppercase tracking-wider text-slate-700">
              Video Source
            </div>
            <div className="grid grid-cols-2 gap-1 rounded-md border border-slate-200 bg-slate-50 p-1 text-xs">
              <button
                type="button"
                disabled={active}
                onClick={() => setSource('webcam')}
                className={`rounded py-1.5 font-semibold transition-colors ${
                  source === 'webcam' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                Webcam
              </button>
              <button
                type="button"
                disabled={active}
                onClick={() => setSource('stream')}
                className={`rounded py-1.5 font-semibold transition-colors ${
                  source === 'stream' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                Drone / RTSP
              </button>
            </div>

            {source === 'webcam' ? (
              <div className="flex gap-2">
                <select className="input" value={cam} disabled={active} onChange={(e) => setCam(e.target.value)}>
                  {[...new Set([Number(cam), ...cams.map((c) => c.index)])].map((i) => (
                    <option key={i} value={i}>
                      Camera {i}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="btn shrink-0"
                  disabled={active || busy}
                  onClick={() => act(async () => setCams(await api('/cameras')), 'Camera scan complete')}
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Scan
                </button>
              </div>
            ) : (
              <input
                className="input font-mono text-xs"
                placeholder="rtsp://192.168.1.10:554/stream"
                value={url}
                disabled={active}
                onChange={(e) => setUrl(e.target.value)}
              />
            )}

            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-600">Connection status</span>
              <span className="font-mono font-semibold text-slate-900">{st?.camera_status || 'disconnected'}</span>
            </div>
          </div>

          <div className="card space-y-3.5">
            <div className="flex items-center justify-between border-b border-slate-200 pb-2">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700">Detection Controls</span>
              {!isAdmin && <span className="text-[11px] font-medium text-amber-600">Admin only</span>}
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="font-medium text-slate-700">Confidence threshold</span>
                <span className="font-mono font-bold text-emerald-700">{thr}%</span>
              </div>
              <input
                type="range"
                min="10"
                max="95"
                step="1"
                value={thr}
                disabled={!isAdmin}
                className="sar-slider w-full"
                onChange={(e) => setThr(+e.target.value)}
                onMouseUp={() => saveSetting({ confidence_threshold: thr / 100 }).catch((e) => toast(e.message, 'error'))}
                onTouchEnd={() => saveSetting({ confidence_threshold: thr / 100 })}
              />
            </div>

            <Toggle
              label="Automatic rescue alerts"
              hint="Queue WhatsApp/SMS alerts when confirmed"
              checked={settings?.auto_alert}
              disabled={!isAdmin}
              onChange={(v) => saveSetting({ auto_alert: v })}
            />
            <Toggle
              label="Tiled high-resolution mode"
              hint="Sliding-window inference for small aerial targets (slower)"
              checked={settings?.tiled_inference}
              disabled={!isAdmin}
              onChange={(v) => saveSetting({ tiled_inference: v })}
            />
          </div>

          <div className="card space-y-3">
            <div className="border-b border-slate-200 pb-2 text-xs font-bold uppercase tracking-wider text-slate-700">
              Location Telemetry
            </div>
            <Toggle
              label="Share browser GPS as camera location"
              checked={shareLoc}
              onChange={setShareLoc}
            />
            <div className="flex flex-wrap items-center gap-2 text-xs">
              {st?.gps && <LocBadge type={st.gps.type} />}
              <span className="text-slate-600">{st?.gps?.source}</span>
            </div>
            {gpsState === 'denied' && (
              <div className="rounded border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] font-medium text-amber-800">
                Permission denied — detections will still trigger alerts without coordinates.
              </div>
            )}
            <p className="text-[11px] leading-relaxed text-slate-500">
              Device GPS records the camera or operator position, not the exact coordinates of a detected person.
            </p>
          </div>
        </div>
      </div>
    </Page>
  )
}
