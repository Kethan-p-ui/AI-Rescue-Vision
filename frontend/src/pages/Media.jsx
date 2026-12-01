import { useEffect, useRef, useState } from 'react'
import { Download, FileJson, Upload, X } from 'lucide-react'
import { api, media } from '../services/api'
import { useApp } from '../services/context'
import { Page, Toggle, Pill, SceneAnalysis } from '../components/ui'

export default function Media() {
  const { toast } = useApp()
  const [drag, setDrag] = useState(false)
  const [busy, setBusy] = useState(false)
  const [img, setImg] = useState(null)
  const [job, setJob] = useState(null)
  const [notify, setNotify] = useState(false)
  const [tele, setTele] = useState(null)
  const input = useRef()
  const teleInput = useRef()

  useEffect(() => {
    if (!job || ['done', 'error'].includes(job.state)) return
    const id = setInterval(() => api(`/jobs/${job.id}`).then(setJob).catch(() => {}), 1000)
    return () => clearInterval(id)
  }, [job])

  const upload = async (file) => {
    if (!file) return
    const ext = file.name.split('.').pop().toLowerCase()
    const form = new FormData()
    form.append('file', file)
    form.append('notify', notify)
    setBusy(true)
    setImg(null)
    setJob(null)
    try {
      if (['jpg', 'jpeg', 'png'].includes(ext)) {
        setImg(await api('/detect/image', { method: 'POST', form }))
      } else if (['mp4', 'avi', 'mov'].includes(ext)) {
        if (tele) form.append('telemetry', tele)
        const r = await api('/detect/video', { method: 'POST', form })
        setJob({ id: r.job_id, state: 'running', progress: 0 })
      } else {
        toast('Unsupported file type. Allowed: JPG, JPEG, PNG, MP4, AVI, MOV.', 'error')
      }
    } catch (e) {
      toast(e.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Page
      title="Image & Video Analysis"
      subtitle="Run YOLOv8 person detection on static imagery or recorded flight videos"
    >
      <div className="grid gap-4 lg:grid-cols-12">
        <div
          className={`panel flex flex-col items-center justify-center border-2 border-dashed px-6 py-10 text-center transition-colors lg:col-span-8 ${
            drag ? 'border-emerald-500 bg-emerald-50/40' : 'border-slate-300 bg-white'
          }`}
          onDragOver={(e) => {
            e.preventDefault()
            setDrag(true)
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDrag(false)
            upload(e.dataTransfer.files[0])
          }}
        >
          <div className="flex h-11 w-11 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-blue-600">
            <Upload className="h-5 w-5" />
          </div>
          <div className="mt-3 text-sm font-semibold text-slate-900">Drop an image or video file to analyze</div>
          <div className="mt-1 font-mono text-[11px] text-slate-500">
            Images: JPG, JPEG, PNG (max 25 MB) · Video: MP4, AVI, MOV (max 500 MB)
          </div>
          <button type="button" className="btn btn-green mt-4" disabled={busy} onClick={() => input.current.click()}>
            {busy ? 'Uploading...' : 'Select File'}
          </button>
          <input ref={input} type="file" hidden accept=".jpg,.jpeg,.png,.mp4,.avi,.mov" onChange={(e) => upload(e.target.files[0])} />
        </div>

        <div className="card flex flex-col justify-between space-y-4 lg:col-span-4">
          <div className="space-y-3">
            <div className="border-b border-slate-200 pb-2 text-xs font-bold uppercase tracking-wider text-slate-700">
              Processing Options
            </div>
            <Toggle
              label="Dispatch rescue alerts on detection"
              hint="If disabled, detections are saved to history without alerting operators"
              checked={notify}
              onChange={setNotify}
            />
            <div className="border-t border-slate-100 pt-3">
              <div className="mb-1.5 text-xs font-semibold text-slate-700">Optional Drone Telemetry (JSON)</div>
              <div className="flex items-center gap-2">
                <button type="button" className="btn" onClick={() => teleInput.current.click()}>
                  <FileJson className="h-3.5 w-3.5 text-blue-600" /> {tele ? tele.name : 'Attach telemetry.json'}
                </button>
                {tele && (
                  <button type="button" className="btn px-2" onClick={() => setTele(null)} aria-label="Clear telemetry">
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
              <input
                ref={teleInput}
                type="file"
                hidden
                accept=".json"
                onChange={(e) => setTele(e.target.files[0] || null)}
              />
              <div className="mt-1.5 font-mono text-[10px] text-slate-500">
                Schema: {'[{t, lat, lon, alt_agl, yaw, pitch, hfov}]'}
              </div>
            </div>
          </div>

          <div className="rounded border border-slate-200 bg-slate-50 p-2.5 text-[11px] leading-relaxed text-slate-600">
            Uploaded media uses embedded EXIF GPS or attached telemetry when present; otherwise location is recorded as unavailable (or simulated in Demo mode).
          </div>
        </div>
      </div>

      {img && (
        <div className="card space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Pill color={img.person_count > 0 ? '#dc2626' : '#059669'}>
                {img.person_count} person(s) detected
              </Pill>
              <span className="font-mono text-slate-600">Inference: {img.inference_ms} ms</span>
              {img.detection_id && (
                <span className="font-mono text-blue-700">
                  Saved ID: <b>{img.detection_id}</b>
                </span>
              )}
            </div>
            <a className="btn btn-green" href={media(img.annotated_url, '&download=true')}>
              <Download className="h-3.5 w-3.5" /> Download Annotated Image
            </a>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Original</div>
              <img className="w-full rounded-md border border-slate-200 bg-slate-950" src={media(img.original_url)} alt="Original" />
            </div>
            <div>
              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Annotated Output</div>
              <img className="w-full rounded-md border border-slate-200 bg-slate-950" src={media(img.annotated_url)} alt="Annotated" />
            </div>
          </div>

          {img.detections.length > 0 && (
            <div className="overflow-hidden rounded-md border border-slate-200">
              <table className="w-full">
                <thead>
                  <tr>
                    <th className="th">Target</th>
                    <th className="th">Confidence</th>
                    <th className="th">Bounding Box (px)</th>
                  </tr>
                </thead>
                <tbody>
                  {img.detections.map((d, i) => (
                    <tr key={i} className="border-t border-slate-100">
                      <td className="td text-xs font-semibold text-slate-800">Person #{i + 1}</td>
                      <td className="td font-mono text-xs font-bold text-emerald-700">{d.confidence_pct}%</td>
                      <td className="td font-mono text-xs text-slate-600">[{d.bbox.join(', ')}]</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {img.detection_id && <SceneAnalysis detectionId={img.detection_id} />}
        </div>
      )}

      {job && (
        <div className="card space-y-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="font-bold text-slate-900">Video Processing Job</span>
              <Pill color={job.state === 'done' ? '#059669' : job.state === 'error' ? '#dc2626' : '#2563eb'}>
                {job.state.toUpperCase()}
              </Pill>
            </div>
            <span className="font-mono font-semibold text-blue-700">{Math.round((job.progress || 0) * 100)}%</span>
          </div>

          {job.error && <div className="font-medium text-red-600">{job.error}</div>}

          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
            <div
              className="h-full bg-emerald-600 transition-all duration-300"
              style={{ width: `${Math.round((job.progress || 0) * 100)}%` }}
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-slate-600">
            <span className="font-mono">
              Frames: {job.frames}/{job.total_frames || '?'} · Max persons/frame: {job.max_persons} · Unique tracked:{' '}
              {job.unique_tracked} · Events saved: {job.events?.length ?? 0}
            </span>
            {job.download_url && (
              <a className="btn btn-green" href={media(job.download_url)}>
                <Download className="h-3.5 w-3.5" /> Download Processed Video
              </a>
            )}
          </div>
        </div>
      )}
    </Page>
  )
}
