import { Fragment, useEffect, useState } from 'react'
import { ChevronDown, ChevronRight, Download, Search } from 'lucide-react'
import { api, media, fmtTime, downloadWithAuth } from '../services/api'
import { useApp } from '../services/context'
import { Page, AlertPill, StatusPill, LocBadge, ImageModal, SceneAnalysis } from '../components/ui'

export default function History() {
  const { tick, toast } = useApp()
  const [f, setF] = useState({ q: '', alert_status: '', verification: '', has_location: '', min_conf: '' })
  const [data, setData] = useState({ total: 0, items: [] })
  const [open, setOpen] = useState(null)
  const [preview, setPreview] = useState(null)

  const qs = () =>
    Object.entries(f)
      .filter(([, v]) => v !== '')
      .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
      .join('&')

  useEffect(() => {
    api(`/detections?${qs()}`)
      .then(setData)
      .catch((e) => toast(e.message, 'error'))
  }, [f, tick]) // eslint-disable-line

  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })

  return (
    <Page
      title="Detection History"
      subtitle="Searchable event log with captured evidence, location provenance, and alert status"
      actions={
        <button
          type="button"
          className="btn btn-green"
          onClick={() => downloadWithAuth(`/detections/export/csv?${qs()}`, 'detections.csv').catch((e) => toast(e.message, 'error'))}
        >
          <Download className="h-3.5 w-3.5" /> Export CSV
        </button>
      }
    >
      <div className="panel grid gap-2.5 p-3 md:grid-cols-5">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
          <input
            className="input pl-8"
            placeholder="Search ID, source, place"
            value={f.q}
            onChange={set('q')}
          />
        </div>
        <select className="input" value={f.alert_status} onChange={set('alert_status')}>
          <option value="">All alert statuses</option>
          {['delivered', 'queued', 'simulated', 'pending', 'failed', 'skipped'].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <select className="input" value={f.verification} onChange={set('verification')}>
          <option value="">All verification states</option>
          {['unverified', 'in_progress', 'rescued', 'false_alarm'].map((s) => (
            <option key={s} value={s}>
              {s.replace('_', ' ')}
            </option>
          ))}
        </select>
        <select className="input" value={f.has_location} onChange={set('has_location')}>
          <option value="">Location: any</option>
          <option value="true">With coordinates</option>
          <option value="false">Without coordinates</option>
        </select>
        <input className="input" type="number" placeholder="Min confidence %" value={f.min_conf} onChange={set('min_conf')} />
      </div>

      <div className="panel overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr>
              {['ID', 'Frame', 'Count', 'Confidence', 'Timestamp', 'Coordinates', 'Location Type', 'Operators', 'Alert', 'Status', ''].map(
                (h) => (
                  <th key={h} className="th">
                    {h}
                  </th>
                )
              )}
            </tr>
          </thead>
          <tbody>
            {data.items.map((d) => (
              <Fragment key={d.detection_id}>
                <tr className="border-t border-slate-100 hover:bg-slate-50/80">
                  <td className="td font-mono text-xs font-bold text-slate-900">{d.detection_id}</td>
                  <td className="td">
                    {d.image_url ? (
                      <button
                        type="button"
                        onClick={() => setPreview({ id: d.detection_id, url: d.image_url })}
                        className="overflow-hidden rounded border border-slate-200 bg-slate-950 hover:border-emerald-500"
                      >
                        <img src={media(d.image_url)} className="h-11 w-16 object-cover" alt={d.detection_id} />
                      </button>
                    ) : (
                      '—'
                    )}
                  </td>
                  <td className="td font-mono text-xs font-semibold text-slate-900">{d.person_count}</td>
                  <td className="td font-mono text-xs font-bold text-emerald-700">{d.confidence_pct.toFixed(1)}%</td>
                  <td className="td whitespace-nowrap font-mono text-xs text-slate-500">{fmtTime(d.detected_at)}</td>
                  <td className="td font-mono text-xs text-blue-800">
                    {d.latitude != null ? (
                      `${d.latitude.toFixed(5)}, ${d.longitude.toFixed(5)}`
                    ) : (
                      <span className="font-sans text-slate-400">Unavailable</span>
                    )}
                  </td>
                  <td className="td">
                    <LocBadge type={d.location_type} />
                  </td>
                  <td className="td font-mono text-xs text-slate-600">{d.operators_masked.join(', ') || '—'}</td>
                  <td className="td">
                    <AlertPill status={d.alert_status} />
                  </td>
                  <td className="td">
                    <StatusPill status={d.verification_status} />
                  </td>
                  <td className="td whitespace-nowrap text-right">
                    <button
                      type="button"
                      className="btn mr-1.5"
                      onClick={() => setOpen(open === d.detection_id ? null : d.detection_id)}
                    >
                      {open === d.detection_id ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                      Details
                    </button>
                    {d.image_url && (
                      <a className="btn" href={media(d.image_url, '&download=true')} title="Download annotated frame">
                        <Download className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </td>
                </tr>
                {open === d.detection_id && (
                  <tr>
                    <td colSpan={11} className="border-t border-slate-200 bg-slate-50/70 p-4">
                      <Detail id={d.detection_id} onOpenImage={(kinds) => setPreview({ id: d.detection_id, url: d.image_url, kinds })} />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
        {!data.items.length && <div className="p-8 text-center text-xs text-slate-400">No detection events match your filters.</div>}
      </div>

      <div className="font-mono text-xs text-slate-500">{data.total} total detection event(s)</div>

      <ImageModal
        open={!!preview}
        detectionId={preview?.id}
        imageUrl={preview?.url}
        kinds={preview?.kinds || ['annotated']}
        onClose={() => setPreview(null)}
      />
    </Page>
  )
}

function Detail({ id, onOpenImage }) {
  const [d, setD] = useState(null)
  useEffect(() => {
    api(`/detections/${id}`).then(setD)
  }, [id])

  if (!d) return <div className="text-xs text-slate-500">Loading event details...</div>

  return (
    <div className="grid gap-4 text-xs md:grid-cols-3">
      <div className="space-y-1.5">
        <div className="text-[11px] font-bold uppercase tracking-wider text-slate-600">Captured Artifacts</div>
        <div className="flex flex-wrap gap-2">
          {d.images.map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => onOpenImage(d.images)}
              className="group overflow-hidden rounded border border-slate-200 bg-slate-950 text-left"
            >
              <img src={media(d.image_url, `&kind=${k}`)} className="h-20 w-28 object-cover" alt={k} />
              <div className="bg-white px-2 py-0.5 text-[10px] font-semibold capitalize text-slate-600 group-hover:text-emerald-700">
                {k}
              </div>
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-1.5 text-slate-700">
        <div className="text-[11px] font-bold uppercase tracking-wider text-slate-600">Metadata</div>
        <div>
          Source: <span className="font-mono font-semibold text-slate-900">{d.camera_source}</span> ({d.mode})
        </div>
        <div>
          Tracker ID: <span className="font-mono font-semibold text-slate-900">{d.track_id ?? '—'}</span>{' '}
          <span className="text-slate-500">(temporary label)</span>
        </div>
        <div>Place: {d.location_name || '—'}</div>
        {d.maps_link && (
          <a className="inline-block font-semibold text-blue-600 underline" href={d.maps_link} target="_blank" rel="noreferrer">
            Open in Google Maps
          </a>
        )}
      </div>

      <div className="space-y-1.5">
        <div className="text-[11px] font-bold uppercase tracking-wider text-slate-600">Notification Dispatch</div>
        {d.notifications.map((n) => (
          <div key={n.id} className="flex flex-wrap items-center gap-1.5">
            <span className="font-semibold uppercase text-slate-600">{n.channel}</span>
            <span>→</span>
            <span className="font-mono text-slate-900">{n.recipient_masked}</span>
            <AlertPill status={n.status} />
            {n.error && <span className="text-[11px] font-medium text-red-600">{n.error}</span>}
          </div>
        ))}
        {!d.notifications.length && <div className="text-slate-400">No notifications queued for this event.</div>}
      </div>
      <div className="md:col-span-3">
        <SceneAnalysis detectionId={d.detection_id} initialSummary={d.ai_summary} initialAt={d.ai_analyzed_at} />
      </div>
    </div>
  )
}
