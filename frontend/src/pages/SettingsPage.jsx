import { useEffect, useState } from 'react'
import { Plus, RotateCw, Save, Send, Trash2 } from 'lucide-react'
import { api, fmtTime } from '../services/api'
import { useApp } from '../services/context'
import { Page, Field, Toggle, AlertPill, ConfirmModal, Pill } from '../components/ui'

export default function SettingsPage() {
  const { settings, live, loadSettings, toast, isAdmin, tick } = useApp()
  const [ops, setOps] = useState([])
  const [form, setForm] = useState(null)
  const [nu, setNu] = useState({ name: '', phone: '', opt_in: false })
  const [logs, setLogs] = useState([])
  const [modal, setModal] = useState(null)

  const loadOps = () => api('/operators').then(setOps).catch((e) => toast(e.message, 'error'))
  const loadLogs = () => api('/notifications').then(setLogs).catch(() => {})

  useEffect(() => {
    loadOps()
  }, []) // eslint-disable-line

  useEffect(() => {
    loadLogs()
  }, [tick])

  useEffect(() => {
    if (settings) setForm(settings)
  }, [settings])

  const guard = (fn, ok) => async (...a) => {
    try {
      await fn(...a)
      ok && toast(ok)
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  const updOp = guard(async (id, patch) => {
    await api(`/operators/${id}`, { method: 'PUT', body: patch })
    await loadOps()
  }, 'Operator updated')

  const addOp = guard(async () => {
    await api('/operators', { method: 'POST', body: nu })
    setNu({ name: '', phone: '', opt_in: false })
    await loadOps()
  }, 'Operator added')

  const confirmDelete = (o) =>
    setModal({
      title: 'Delete rescue operator',
      message: `Remove ${o.name} (${o.phone}) from the rescue notification list?`,
      confirmLabel: 'Delete operator',
      tone: 'red',
      onConfirm: async () => {
        setModal(null)
        await guard(async () => {
          await api(`/operators/${o.id}`, { method: 'DELETE' })
          await loadOps()
        }, 'Operator removed')()
      },
    })

  const confirmTest = (o) =>
    setModal({
      title: 'Send test rescue alert',
      message:
        form?.mode === 'live'
          ? `Target: ${o.phone}\n\nLIVE MODE is active. A real WhatsApp/SMS message will be sent if provider credentials and opt-in are active.`
          : `Target: ${o.phone}\n\nDEMO MODE is active. This alert will be simulated in the notification log and no real message will be sent.`,
      confirmLabel: 'Send test alert',
      tone: 'green',
      onConfirm: async () => {
        setModal(null)
        await guard(async () => {
          const r = await api(`/operators/${o.id}/test`, { method: 'POST', body: { confirm: true } })
          toast(
            r.results.map((x) => `${x.channel}: ${x.status}${x.error ? ' — ' + x.error : ''}`).join(' | ') ||
              'No channel enabled'
          )
          loadLogs()
        })()
      },
    })

  const num = (v) => (v === '' || v === null ? null : Number(v))

  const save = guard(async () => {
    const keys = [
      'mode',
      'live_alerts_enabled',
      'whatsapp_enabled',
      'sms_enabled',
      'confidence_threshold',
      'alert_cooldown_seconds',
      'realert_seconds',
      'min_consecutive_frames',
      'camera_index',
      'stream_url',
      'manual_latitude',
      'manual_longitude',
      'use_simulated_gps',
      'simulated_base_latitude',
      'simulated_base_longitude',
      'camera_hfov_deg',
      'ground_elevation_m',
      'tiled_inference',
      'imgsz',
      'retention_days',
      'save_original',
      'save_crop',
      'reverse_geocoding',
    ]
    const body = Object.fromEntries(
      keys.map((k) => [k, k.includes('latitude') || k.includes('longitude') || k === 'camera_hfov_deg' ? num(form[k]) : form[k]])
    )
    await api('/settings', { method: 'PUT', body })
    await loadSettings()
  }, 'Configuration saved')

  const retry = guard(async (id) => {
    await api(`/notifications/${id}/retry`, { method: 'POST' })
    loadLogs()
  }, 'Retry dispatched')

  if (!form) return null

  const S = (k) => (e) =>
    setForm({
      ...form,
      [k]: e.target.type === 'number' ? (e.target.value === '' ? '' : Number(e.target.value)) : e.target.value,
    })
  const T = (k) => (v) => setForm({ ...form, [k]: v })
  const dis = !isAdmin

  return (
    <Page
      title="Operator Settings"
      subtitle="Manage alert recipients, messaging providers, detection parameters, and GPS calibration"
      actions={
        isAdmin && (
          <button type="button" className="btn btn-green" onClick={save}>
            <Save className="h-3.5 w-3.5" /> Save Settings
          </button>
        )
      }
    >
      {!isAdmin && (
        <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-800">
          View-only mode — administrator authentication is required to modify operators or system settings.
        </div>
      )}

      <div className="card space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-2">
          <div>
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-800">Rescue Operators</h2>
            <p className="mt-0.5 text-[11px] text-slate-500">
              Stored in SQLite (overrides initial .env default). Numbers must use E.164 format (e.g. +917416021172).
            </p>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr>
                {['Operator Name', 'Mobile (E.164)', 'WhatsApp', 'SMS', 'Opted In', 'Active', ''].map((h) => (
                  <th key={h} className="th">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ops.map((o) => (
                <OpRow
                  key={o.id}
                  o={o}
                  dis={dis}
                  onUpdate={updOp}
                  onDelete={confirmDelete}
                  onTest={confirmTest}
                />
              ))}
            </tbody>
          </table>
        </div>

        {isAdmin && (
          <div className="grid items-center gap-2.5 border-t border-slate-200 pt-3 md:grid-cols-12">
            <div className="md:col-span-3">
              <input
                className="input"
                placeholder="Operator name"
                value={nu.name}
                onChange={(e) => setNu({ ...nu, name: e.target.value })}
              />
            </div>
            <div className="md:col-span-3">
              <input
                className="input font-mono"
                placeholder="+91XXXXXXXXXX"
                value={nu.phone}
                onChange={(e) => setNu({ ...nu, phone: e.target.value })}
              />
            </div>
            <div className="md:col-span-4">
              <Toggle label="Recipient opted in to receive alerts" checked={nu.opt_in} onChange={(v) => setNu({ ...nu, opt_in: v })} />
            </div>
            <div className="md:col-span-2 md:text-right">
              <button type="button" className="btn btn-green w-full md:w-auto" onClick={addOp}>
                <Plus className="h-3.5 w-3.5" /> Add Operator
              </button>
            </div>
          </div>
        )}

        <p className="text-[11px] text-slate-500">
          In Live mode, messages are only dispatched to active operators who have confirmed opt-in. For Twilio WhatsApp sandbox, the operator must also join the sandbox first.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card space-y-4">
          <div className="border-b border-slate-200 pb-2 text-xs font-bold uppercase tracking-wider text-slate-800">
            Operational Mode &amp; Detection Rules
          </div>

          <Field label="System mode">
            <select className="input" disabled={dis} value={form.mode} onChange={S('mode')}>
              <option value="demo">Demo mode (simulated alerts, optional simulated GPS)</option>
              <option value="live">Live mode (real camera, real GPS, real provider dispatch)</option>
            </select>
          </Field>

          <Toggle
            label="Enable live alerts"
            hint="Disabled by default until Twilio credentials and opt-in are verified"
            checked={form.live_alerts_enabled}
            disabled={dis}
            onChange={T('live_alerts_enabled')}
          />

          <div className="flex flex-wrap gap-2 rounded-md border border-slate-200 bg-slate-50 p-2.5">
            <Pill color={live?.whatsapp_configured ? '#059669' : '#64748b'}>
              WhatsApp: {live?.whatsapp_configured ? 'Configured' : 'Not configured'}
            </Pill>
            <Pill color={live?.sms_configured ? '#059669' : '#64748b'}>
              SMS: {live?.sms_configured ? 'Configured' : 'Not configured'}
            </Pill>
            <Pill color={live?.public_media_url ? '#059669' : '#d97706'}>
              Public Media URL: {live?.public_media_url ? 'Set' : 'Unset'}
            </Pill>
          </div>

          <div className="space-y-2.5 border-t border-slate-100 pt-3">
            <Toggle label="Send WhatsApp notifications" checked={form.whatsapp_enabled} disabled={dis} onChange={T('whatsapp_enabled')} />
            <Toggle label="Send SMS notifications" checked={form.sms_enabled} disabled={dis} onChange={T('sms_enabled')} />
          </div>

          <div className="grid grid-cols-2 gap-3 border-t border-slate-100 pt-3">
            <Field label="Confidence threshold (0.05–0.99)">
              <input type="number" step="0.05" className="input font-mono" disabled={dis} value={form.confidence_threshold} onChange={S('confidence_threshold')} />
            </Field>
            <Field label="Alert cooldown (sec)">
              <input type="number" className="input font-mono" disabled={dis} value={form.alert_cooldown_seconds} onChange={S('alert_cooldown_seconds')} />
            </Field>
            <Field label="Min. consecutive frames">
              <input type="number" className="input font-mono" disabled={dis} value={form.min_consecutive_frames} onChange={S('min_consecutive_frames')} />
            </Field>
            <Field label="Re-alert interval (sec, 0 = off)">
              <input type="number" className="input font-mono" disabled={dis} value={form.realert_seconds} onChange={S('realert_seconds')} />
            </Field>
            <Field label="Input resolution (px)">
              <input type="number" step="32" className="input font-mono" disabled={dis} value={form.imgsz} onChange={S('imgsz')} />
            </Field>
            <Field label="Retention days (0 = keep all)">
              <input type="number" className="input font-mono" disabled={dis} value={form.retention_days} onChange={S('retention_days')} />
            </Field>
          </div>

          <div className="space-y-2.5 border-t border-slate-100 pt-3">
            <Toggle label="Tiled high-resolution inference" checked={form.tiled_inference} disabled={dis} onChange={T('tiled_inference')} />
            <Toggle label="Save original unannotated frame" checked={form.save_original} disabled={dis} onChange={T('save_original')} />
            <Toggle label="Save cropped person image" checked={form.save_crop} disabled={dis} onChange={T('save_crop')} />
          </div>
        </div>

        <div className="card space-y-4">
          <div className="border-b border-slate-200 pb-2 text-xs font-bold uppercase tracking-wider text-slate-800">
            Camera &amp; GPS Calibration
          </div>

          <div className="grid grid-cols-2 gap-3">
            <Field label="Default webcam index">
              <input type="number" className="input font-mono" disabled={dis} value={form.camera_index} onChange={S('camera_index')} />
            </Field>
            <Field label="Drone / IP stream URL">
              <input className="input font-mono" disabled={dis} value={form.stream_url || ''} onChange={S('stream_url')} placeholder="rtsp://..." />
            </Field>
            <Field label="Manual camera latitude">
              <input type="number" step="any" className="input font-mono" disabled={dis} value={form.manual_latitude ?? ''} onChange={S('manual_latitude')} />
            </Field>
            <Field label="Manual camera longitude">
              <input type="number" step="any" className="input font-mono" disabled={dis} value={form.manual_longitude ?? ''} onChange={S('manual_longitude')} />
            </Field>
            <Field label="Camera horizontal FOV (°)" hint="Used for drone target projection">
              <input type="number" className="input font-mono" disabled={dis} value={form.camera_hfov_deg ?? ''} onChange={S('camera_hfov_deg')} />
            </Field>
            <Field label="Ground elevation (m)">
              <input type="number" className="input font-mono" disabled={dis} value={form.ground_elevation_m ?? 0} onChange={S('ground_elevation_m')} />
            </Field>
          </div>

          <Toggle
            label="Reverse geocoding (OpenStreetMap Nominatim)"
            checked={form.reverse_geocoding}
            disabled={dis}
            onChange={T('reverse_geocoding')}
          />

          <div className="space-y-3 border-t border-slate-100 pt-3">
            <Toggle
              label="Use SIMULATED GPS coordinates in Demo mode"
              hint="Always labelled SIMULATED and never used in Live mode"
              checked={form.use_simulated_gps}
              disabled={dis}
              onChange={T('use_simulated_gps')}
            />
            <div className="grid grid-cols-2 gap-3">
              <Field label="Simulated base latitude">
                <input type="number" step="any" className="input font-mono" disabled={dis} value={form.simulated_base_latitude} onChange={S('simulated_base_latitude')} />
              </Field>
              <Field label="Simulated base longitude">
                <input type="number" step="any" className="input font-mono" disabled={dis} value={form.simulated_base_longitude} onChange={S('simulated_base_longitude')} />
              </Field>
            </div>
          </div>
        </div>
      </div>

      <div className="panel overflow-x-auto">
        <div className="border-b border-slate-200 px-4 py-3 text-xs font-bold uppercase tracking-wider text-slate-800">
          Notification Dispatch Log
        </div>
        <table className="w-full">
          <thead>
            <tr>
              {['Updated', 'Detection', 'Channel', 'Recipient', 'Status', 'Attempts', 'Error', ''].map((h) => (
                <th key={h} className="th">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {logs.map((n) => (
              <tr key={n.id} className="border-t border-slate-100">
                <td className="td whitespace-nowrap font-mono text-xs text-slate-500">{fmtTime(n.updated_at)}</td>
                <td className="td font-mono text-xs font-semibold text-slate-900">{n.detection_id || (n.is_test ? 'SAR-TEST' : '—')}</td>
                <td className="td text-xs font-semibold uppercase text-blue-700">{n.channel}</td>
                <td className="td font-mono text-xs text-slate-700">{n.recipient_masked}</td>
                <td className="td">
                  <AlertPill status={n.status} />
                </td>
                <td className="td font-mono text-xs">{n.attempts}</td>
                <td className="td max-w-xs truncate text-xs font-medium text-red-600" title={n.error}>
                  {n.error}
                </td>
                <td className="td text-right">
                  {isAdmin && ['failed', 'skipped', 'retrying'].includes(n.status) && (
                    <button type="button" className="btn" onClick={() => retry(n.id)}>
                      <RotateCw className="h-3 w-3" /> Retry
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!logs.length && <div className="p-6 text-center text-xs text-slate-400">No notifications recorded yet.</div>}
      </div>

      <ConfirmModal
        open={!!modal}
        title={modal?.title}
        message={modal?.message}
        confirmLabel={modal?.confirmLabel}
        tone={modal?.tone}
        onConfirm={modal?.onConfirm}
        onCancel={() => setModal(null)}
      />
    </Page>
  )
}

function OpRow({ o, dis, onUpdate, onDelete, onTest }) {
  const [phone, setPhone] = useState(o.phone ?? o.phone_masked)
  const [name, setName] = useState(o.name)
  const dirty = !dis && (phone !== o.phone || name !== o.name)

  return (
    <tr className="border-t border-slate-100">
      <td className="td">
        <input className="input" disabled={dis} value={name} onChange={(e) => setName(e.target.value)} />
      </td>
      <td className="td">
        <input className="input font-mono" disabled={dis} value={phone} onChange={(e) => setPhone(e.target.value)} />
      </td>
      {['whatsapp_enabled', 'sms_enabled', 'opt_in', 'active'].map((k) => (
        <td key={k} className="td">
          <input
            type="checkbox"
            className="h-4 w-4 accent-emerald-600"
            disabled={dis}
            checked={!!o[k]}
            onChange={(e) => onUpdate(o.id, { [k]: e.target.checked })}
          />
        </td>
      ))}
      <td className="td whitespace-nowrap text-right">
        {dirty && (
          <button type="button" className="btn btn-green mr-1.5" onClick={() => onUpdate(o.id, { name, phone })}>
            <Save className="h-3.5 w-3.5" /> Save
          </button>
        )}
        {!dis && (
          <>
            <button type="button" className="btn mr-1.5" onClick={() => onTest(o)}>
              <Send className="h-3.5 w-3.5 text-blue-600" /> Test Alert
            </button>
            <button type="button" className="btn btn-red px-2" onClick={() => onDelete(o)} title="Delete operator">
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </>
        )}
      </td>
    </tr>
  )
}
