import { useEffect, useState } from 'react'
import { AlertCircle, CheckCircle2 } from 'lucide-react'
import { api, media, fmtTime } from '../services/api'
import { Page, Stat } from '../components/ui'

const pct = (v) => (v == null ? 'Not evaluated' : `${(v * 100).toFixed(1)}%`)

export default function Performance() {
  const [p, setP] = useState(null)
  useEffect(() => {
    api('/performance').then(setP)
  }, [])

  if (!p) return null
  const e = p.evaluation

  return (
    <Page
      title="Model Performance"
      subtitle="Measured evaluation metrics and live runtime inference telemetry"
    >
      <div
        className={`flex items-start gap-3 rounded-lg border p-4 text-xs leading-relaxed ${
          e
            ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
            : 'border-amber-200 bg-amber-50 text-amber-900'
        }`}
      >
        {e ? (
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
        ) : (
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
        )}
        <div>
          Only <b>measured</b> values are reported. Dataset metrics (Precision, Recall, mAP) are populated only after running{' '}
          <code className="rounded bg-white px-1.5 py-0.5 font-mono text-slate-900">python training/evaluate.py</code>. Per-detection confidence shown on bounding boxes is not model accuracy.
          {!e && (
            <div className="mt-1 font-medium text-amber-800">
              No evaluation run found yet — metrics display “Not evaluated” rather than fabricated numbers.
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Precision" value={pct(e?.precision)} tone="blue" />
        <Stat label="Recall" value={pct(e?.recall)} tone="blue" />
        <Stat label="mAP@50" value={pct(e?.map50)} tone="green" />
        <Stat label="mAP@50:95" value={pct(e?.map50_95)} tone="green" />
        <Stat label="FPS (live, measured)" value={p.runtime.fps ?? 'Standby'} sub={p.runtime.device || 'Run live detection'} />
        <Stat label="Inference latency" value={p.runtime.inference_ms ? `${p.runtime.inference_ms} ms` : 'Standby'} />
        <Stat label="Model weight size" value={p.model.size_mb ? `${p.model.size_mb} MB` : '—'} sub={p.model.model} />
        <Stat
          label="Model status"
          value={p.model.status}
          tone={p.model.status === 'ready' ? 'green' : 'red'}
          sub={p.model.message}
        />
      </div>

      {e && (
        <div className="card font-mono text-xs text-slate-700">
          Evaluated on <b>{e.dataset}</b> ({e.images} images) with <b>{e.model}</b> at {fmtTime(e.evaluated_at)} · imgsz{' '}
          {e.imgsz} · conf {e.conf}
        </div>
      )}

      <div className="card space-y-3">
        <div className="border-b border-slate-200 pb-2 text-xs font-bold uppercase tracking-wider text-slate-800">
          Confusion Matrix
        </div>
        {p.confusion_matrix_url ? (
          <img src={media(p.confusion_matrix_url)} className="max-w-2xl rounded border border-slate-200" alt="Confusion matrix" />
        ) : (
          <div className="py-6 text-center text-xs text-slate-400">Not evaluated</div>
        )}
      </div>
    </Page>
  )
}
