import { useEffect, useState } from 'react'
import { X, Download, AlertTriangle, ScanSearch, RefreshCw } from 'lucide-react'
import { api, fmtTime, STATUS_COLORS, STATUS_LABELS, LOC_TYPES, media } from '../services/api'

export function Stat({ label, value, sub, tone, icon: Icon }) {
  const valueTone =
    tone === 'red'
      ? 'text-red-600'
      : tone === 'green'
        ? 'text-emerald-700'
        : tone === 'amber'
          ? 'text-amber-600'
          : tone === 'blue'
            ? 'text-blue-700'
            : 'text-slate-900'
  const iconTone =
    tone === 'red'
      ? 'text-red-500'
      : tone === 'green'
        ? 'text-emerald-600'
        : tone === 'amber'
          ? 'text-amber-500'
          : 'text-blue-600'
  return (
    <div className="panel px-3.5 py-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</span>
        {Icon && <Icon className={`h-3.5 w-3.5 ${iconTone}`} />}
      </div>
      <div className={`mt-1.5 font-mono text-xl font-semibold tabular-nums tracking-tight ${valueTone}`}>
        {value ?? '—'}
      </div>
      {sub && <div className="mt-1 text-[11px] leading-tight text-slate-500">{sub}</div>}
    </div>
  )
}

export function Pill({ children, color = '#475569', dot = true }) {
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap"
      style={{ backgroundColor: `${color}12`, borderColor: `${color}35`, color }}
    >
      {dot && <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: color }} />}
      {children}
    </span>
  )
}

export function StatusPill({ status }) {
  return <Pill color={STATUS_COLORS[status] || '#475569'}>{STATUS_LABELS[status] || status}</Pill>
}

const ALERT_COLORS = {
  delivered: '#059669',
  sent: '#0284c7',
  queued: '#0284c7',
  simulated: '#7c3aed',
  pending: '#d97706',
  retrying: '#d97706',
  failed: '#dc2626',
  skipped: '#475569',
  not_requested: '#64748b',
  no_operator: '#dc2626',
}

export function AlertPill({ status }) {
  const label = status === 'sent' || status === 'queued' ? 'Accepted by provider' : status?.replace(/_/g, ' ')
  return <Pill color={ALERT_COLORS[status] || '#475569'}>{label}</Pill>
}

export function LocBadge({ type }) {
  const color = type === 'unavailable' ? '#64748b' : type === 'simulated' ? '#7c3aed' : '#2563eb'
  return <Pill color={color}>{LOC_TYPES[type] || type}</Pill>
}

export function Page({ title, subtitle, children, actions }) {
  return (
    <div className="mx-auto max-w-[1440px] space-y-4 bg-white p-4 md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
        <div>
          <h1 className="text-lg font-bold tracking-tight text-slate-900">{title}</h1>
          {subtitle && <p className="mt-0.5 text-xs text-slate-600">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children}
    </div>
  )
}

export function Field({ label, children, hint }) {
  return (
    <label className="block text-xs">
      <span className="mb-1.5 block font-semibold text-slate-700">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[11px] text-slate-500">{hint}</span>}
    </label>
  )
}

export function Toggle({ checked, onChange, label, disabled, hint }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div>
        <span className={`text-xs font-medium ${disabled ? 'text-slate-400' : 'text-slate-800'}`}>{label}</span>
        {hint && <div className="text-[11px] text-slate-500">{hint}</div>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={!!checked}
        disabled={disabled}
        onClick={() => !disabled && onChange(!checked)}
        className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors focus:outline-none focus:ring-2 focus:ring-emerald-600/30 disabled:cursor-not-allowed disabled:opacity-40 ${
          checked ? 'border-emerald-600 bg-emerald-600' : 'border-slate-300 bg-slate-200'
        }`}
      >
        <span
          className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white shadow-sm transition-transform ${
            checked ? 'translate-x-4' : 'translate-x-0.5'
          }`}
        />
      </button>
    </div>
  )
}

export function ConfirmModal({ open, title, message, confirmLabel = 'Confirm', tone = 'green', onConfirm, onCancel }) {
  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && onCancel()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onCancel])

  if (!open) return null
  return (
    <div className="fixed inset-0 z-[3000] flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[1px]" onClick={onCancel}>
      <div
        className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-5 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start gap-3">
          <div className={`mt-0.5 rounded-md p-2 ${tone === 'red' ? 'bg-red-50 text-red-600' : 'bg-amber-50 text-amber-600'}`}>
            <AlertTriangle className="h-4 w-4" />
          </div>
          <div className="flex-1">
            <h3 className="text-sm font-bold text-slate-900">{title}</h3>
            <p className="mt-1.5 whitespace-pre-line text-xs leading-relaxed text-slate-600">{message}</p>
          </div>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" className="btn" onClick={onCancel}>Cancel</button>
          <button
            type="button"
            className={`btn ${tone === 'red' ? 'btn-red' : 'btn-green'}`}
            onClick={onConfirm}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}

export function ImageModal({ open, detectionId, imageUrl, kinds = ['annotated'], onClose }) {
  const [kind, setKind] = useState(kinds[0] || 'annotated')
  useEffect(() => {
    setKind(kinds[0] || 'annotated')
  }, [detectionId, kinds])

  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open || !imageUrl) return null
  const src = media(imageUrl, `&kind=${kind}`)
  return (
    <div className="fixed inset-0 z-[3000] flex items-center justify-center bg-slate-900/60 p-4" onClick={onClose}>
      <div
        className="w-full max-w-4xl overflow-hidden rounded-lg border border-slate-200 bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3">
          <div className="flex items-center gap-3">
            <span className="font-mono text-sm font-bold text-slate-900">{detectionId}</span>
            <div className="flex gap-1">
              {kinds.map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setKind(k)}
                  className={`rounded px-2.5 py-1 text-xs font-semibold capitalize ${
                    kind === k ? 'bg-emerald-50 text-emerald-700' : 'text-slate-500 hover:bg-slate-100 hover:text-slate-900'
                  }`}
                >
                  {k}
                </button>
              ))}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <a className="btn btn-green" href={media(imageUrl, `&kind=${kind}&download=true`)}>
              <Download className="h-3.5 w-3.5" /> Download
            </a>
            <button type="button" className="btn px-2" onClick={onClose} aria-label="Close">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
        <div className="flex max-h-[78vh] items-center justify-center bg-slate-950 p-2">
          <img src={src} alt={`${detectionId} ${kind}`} className="max-h-[74vh] w-auto rounded object-contain" />
        </div>
      </div>
    </div>
  )
}

export function SceneAnalysis({ detectionId, initialSummary, initialAt, onUpdated }) {
  const [summary, setSummary] = useState(initialSummary || '')
  const [at, setAt] = useState(initialAt || '')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => {
    setSummary(initialSummary || '')
    setAt(initialAt || '')
    setErr('')
  }, [detectionId, initialSummary, initialAt])

  if (!detectionId) return null

  const run = async (force = false) => {
    setBusy(true)
    setErr('')
    try {
      const r = await api(`/detections/${detectionId}/analyze${force ? '?force=true' : ''}`, { method: 'POST' })
      setSummary(r.ai_summary)
      setAt(r.ai_analyzed_at)
      onUpdated?.(r)
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3 text-xs space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-bold uppercase tracking-wider text-blue-700">
          <ScanSearch className="h-3.5 w-3.5" /> AI Scene Analysis (Grok)
        </div>
        <button type="button" className="btn px-2.5 py-1 text-[11px]" disabled={busy} onClick={() => run(!!summary)}>
          <RefreshCw className={`h-3 w-3 ${busy ? 'animate-spin' : ''}`} />
          <span>{busy ? 'Analyzing...' : summary ? 'Re-analyze' : 'Analyze Scene'}</span>
        </button>
      </div>
      {err && <div className="rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] font-medium text-red-700">{err}</div>}
      {summary ? (
        <div className="space-y-1">
          <div className="whitespace-pre-line leading-relaxed text-slate-700">{summary}</div>
          {at && <div className="font-mono text-[10px] text-slate-400">Analyzed {fmtTime(at)}</div>}
        </div>
      ) : (
        !err && <div className="text-[11px] text-slate-500">Run Grok Vision to summarize posture, terrain, and visible hazards for rescue responders.</div>
      )}
    </div>
  )
}
