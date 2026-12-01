import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import { ExternalLink, MapPin, Navigation } from 'lucide-react'
import { api, media, fmtTime, STATUS_COLORS } from '../services/api'
import { useApp } from '../services/context'
import { Page, StatusPill, LocBadge, Toggle, ImageModal, SceneAnalysis } from '../components/ui'

const icon = (color, sim) =>
  L.divIcon({
    className: '',
    iconSize: [20, 20],
    iconAnchor: [10, 10],
    html: `<div class="${color === STATUS_COLORS.unverified ? 'pulse' : ''}" style="width:20px;height:20px;border-radius:50%;background:${color};border:2.5px ${sim ? 'dashed' : 'solid'} #ffffff;box-shadow:0 2px 6px rgba(15,23,42,0.45)"></div>`,
  })

export default function RescueMap() {
  const { tick, toast } = useApp()
  const el = useRef()
  const map = useRef()
  const layer = useRef()
  const circles = useRef()
  const lastTop = useRef(null)
  const fitted = useRef(false)

  const [items, setItems] = useState([])
  const [sel, setSel] = useState(null)
  const [auto, setAuto] = useState(true)
  const [fa, setFa] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const autoRef = useRef(auto)
  autoRef.current = auto

  useEffect(() => {
    map.current = L.map(el.current, { zoomControl: true }).setView([20.59, 78.96], 5)
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '© OpenStreetMap contributors',
    }).addTo(map.current)
    layer.current = L.layerGroup().addTo(map.current)
    circles.current = L.layerGroup().addTo(map.current)
    return () => map.current.remove()
  }, [])

  useEffect(() => {
    api(`/map/markers?include_false_alarms=${fa}`)
      .then(setItems)
      .catch((e) => toast(e.message, 'error'))
  }, [tick, fa, toast])

  useEffect(() => {
    layer.current.clearLayers()
    circles.current.clearLayers()
    items.forEach((d) => {
      const color = STATUS_COLORS[d.verification_status]
      L.marker([d.latitude, d.longitude], { icon: icon(color, d.location_type === 'simulated') })
        .bindTooltip(`${d.detection_id} · ${d.confidence_pct.toFixed(1)}%`)
        .on('click', () => setSel(d.detection_id))
        .addTo(layer.current)
      if (d.location_accuracy) {
        L.circle([d.latitude, d.longitude], {
          radius: d.location_accuracy,
          color,
          weight: 1,
          fillOpacity: 0.1,
        }).addTo(circles.current)
      }
    })
    if (items.length) {
      const top = items[0]
      if (lastTop.current && lastTop.current !== top.detection_id && autoRef.current) {
        map.current.flyTo([top.latitude, top.longitude], Math.max(map.current.getZoom(), 16))
      }
      lastTop.current = top.detection_id
      if (!fitted.current) {
        map.current.fitBounds(
          L.latLngBounds(items.map((d) => [d.latitude, d.longitude])).pad(0.3),
          { maxZoom: 17 }
        )
        fitted.current = true
      }
    }
  }, [items])

  const d = items.find((x) => x.detection_id === sel)
  const fly = (x) => {
    setSel(x.detection_id)
    map.current.flyTo([x.latitude, x.longitude], 17)
  }

  const setStatus = async (status) => {
    try {
      await api(`/detections/${d.detection_id}/status`, { method: 'PUT', body: { status } })
      setItems(await api(`/map/markers?include_false_alarms=${fa}`))
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  return (
    <Page
      title="Rescue Map"
      subtitle="Geolocated detections on OpenStreetMap; events without coordinates are omitted"
      actions={
        <div className="flex flex-wrap items-center gap-4">
          <Toggle label="Auto-center new" checked={auto} onChange={setAuto} />
          <Toggle label="Show false alarms" checked={fa} onChange={setFa} />
        </div>
      }
    >
      <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
        <div className="space-y-2.5">
          <div ref={el} className="h-[580px] w-full overflow-hidden rounded-lg border border-slate-200 shadow-sm" />
          <div className="flex flex-wrap items-center gap-4 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-[11px] text-slate-600 shadow-sm">
            {[
              ['unverified', 'Unverified'],
              ['in_progress', 'Rescue in progress'],
              ['rescued', 'Verified rescued'],
            ].map(([k, l]) => (
              <span key={k} className="inline-flex items-center gap-1.5 font-medium">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: STATUS_COLORS[k] }} />
                {l}
              </span>
            ))}
            <span className="text-slate-500">Dashed border = simulated demo coordinates · Ring = reported accuracy</span>
          </div>
        </div>

        <div className="space-y-3">
          {d ? (
            <div className="card space-y-3 text-xs">
              {d.image_url && (
                <button
                  type="button"
                  onClick={() => setModalOpen(true)}
                  className="block w-full overflow-hidden rounded-md border border-slate-200 bg-slate-950"
                >
                  <img src={media(d.image_url)} className="h-44 w-full object-cover" alt={d.detection_id} />
                </button>
              )}

              <div className="flex items-center justify-between">
                <span className="font-mono text-sm font-bold text-slate-900">{d.detection_id}</span>
                <StatusPill status={d.verification_status} />
              </div>

              <div className="grid grid-cols-2 gap-2 rounded-md border border-slate-200 bg-slate-50 p-2.5 font-mono">
                <div>
                  <div className="text-[10px] font-semibold uppercase text-slate-500">Confidence</div>
                  <div className="font-bold text-emerald-700">{d.confidence_pct.toFixed(1)}%</div>
                </div>
                <div>
                  <div className="text-[10px] font-semibold uppercase text-slate-500">Persons</div>
                  <div className="font-bold text-slate-900">{d.person_count}</div>
                </div>
              </div>

              <div className="space-y-1">
                <div className="flex items-center gap-1.5 font-mono font-semibold text-blue-800">
                  <MapPin className="h-3.5 w-3.5 text-blue-600" />
                  <span>
                    {d.latitude.toFixed(6)}, {d.longitude.toFixed(6)}
                  </span>
                  <span className="font-normal text-slate-500">
                    {d.location_accuracy ? `(±${Math.round(d.location_accuracy)} m)` : ''}
                  </span>
                </div>
                <div className="font-medium text-slate-700">{d.location_name || 'Address unavailable'}</div>
                <div className="flex flex-wrap items-center gap-2 pt-0.5">
                  <LocBadge type={d.location_type} />
                  <span className="text-slate-500">via {d.location_source}</span>
                </div>
                <div className="font-mono text-[11px] text-slate-500">
                  {fmtTime(d.detected_at)} · {d.camera_source}
                </div>
              </div>

              {['camera_location', 'drone_location'].includes(d.location_type) && (
                <div className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] font-medium leading-relaxed text-amber-800">
                  Coordinates reflect camera/drone position, not the exact position of the detected person.
                </div>
              )}

              <div className="flex flex-wrap gap-2">
                <a className="btn btn-green flex-1" href={d.maps_link} target="_blank" rel="noreferrer">
                  <ExternalLink className="h-3.5 w-3.5" /> Google Maps
                </a>
                <a className="btn flex-1" href={d.directions_link} target="_blank" rel="noreferrer">
                  <Navigation className="h-3.5 w-3.5" /> Directions
                </a>
              </div>

              <div className="grid grid-cols-2 gap-1.5 border-t border-slate-200 pt-3">
                <button type="button" className="btn btn-amber" onClick={() => setStatus('in_progress')}>
                  In progress
                </button>
                <button type="button" className="btn btn-green" onClick={() => setStatus('rescued')}>
                  Mark rescued
                </button>
                <button type="button" className="btn" onClick={() => setStatus('false_alarm')}>
                  False alarm
                </button>
                <button type="button" className="btn" onClick={() => setStatus('unverified')}>
                  Reset status
                </button>
              </div>
              <SceneAnalysis detectionId={d.detection_id} initialSummary={d.ai_summary} initialAt={d.ai_analyzed_at} />
            </div>
          ) : (
            <div className="card text-xs text-slate-500">
              Select a marker on the map or choose an entry below to inspect evidence and update verification status.
            </div>
          )}

          <div className="card max-h-64 overflow-auto">
            <div className="mb-2 text-[11px] font-bold uppercase tracking-wider text-slate-600">
              Geolocated Events ({items.length})
            </div>
            <div className="space-y-1">
              {items.map((x) => (
                <button
                  key={x.detection_id}
                  type="button"
                  onClick={() => fly(x)}
                  className={`flex w-full items-center justify-between rounded px-2.5 py-1.5 text-left text-xs transition-colors hover:bg-slate-50 ${
                    x.detection_id === sel ? 'bg-emerald-50 font-semibold text-emerald-800' : 'text-slate-700'
                  }`}
                >
                  <span className="font-mono">
                    {x.detection_id} <span className="text-slate-500">{x.confidence_pct.toFixed(0)}%</span>
                  </span>
                  <span className="font-mono text-[11px] text-slate-500">{fmtTime(x.detected_at)}</span>
                </button>
              ))}
              {!items.length && <div className="py-3 text-center text-xs text-slate-400">No detections with valid coordinates yet.</div>}
            </div>
          </div>
        </div>
      </div>

      <ImageModal open={modalOpen} detectionId={d?.detection_id} imageUrl={d?.image_url} onClose={() => setModalOpen(false)} />
    </Page>
  )
}
