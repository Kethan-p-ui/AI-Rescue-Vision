import { Page } from '../components/ui'

export default function About() {
  return (
    <Page
      title="About AI Rescue Vision"
      subtitle="AI-Based Real-Time Human Detection System for Search and Rescue Using YOLO"
    >
      <div className="card space-y-2">
        <div className="text-sm font-bold text-slate-900">
          AI-Based Real-Time Human Detection System for Search and Rescue Using YOLO
        </div>
        <p className="text-xs leading-relaxed text-slate-600">
          AI Rescue Vision is a search-and-rescue decision-support platform designed to assist rescue teams in locating
          missing or stranded individuals from live webcams, recorded footage, still images, and compatible RTSP/HTTP drone streams.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="card space-y-2">
          <h2 className="text-xs font-bold uppercase tracking-wider text-emerald-700">Core Objectives</h2>
          <ul className="space-y-1.5 text-xs leading-relaxed text-slate-700">
            <li>Detect human targets exclusively (COCO class <code className="rounded bg-slate-100 px-1 font-mono text-slate-900">person</code>) using YOLOv8 inference.</li>
            <li>Track detected individuals across frames via ByteTrack to prevent duplicate alert storms.</li>
            <li>Capture annotated, original, and cropped evidence frames with unique detection IDs.</li>
            <li>Record device GPS or drone telemetry, generate Google Maps links, and visualize events on OpenStreetMap.</li>
            <li>Dispatch WhatsApp and SMS notifications via an asynchronous queue with retry and delivery tracking.</li>
          </ul>
        </div>

        <div className="card space-y-2">
          <h2 className="text-xs font-bold uppercase tracking-wider text-blue-700">Processing Pipeline</h2>
          <p className="text-xs leading-relaxed text-slate-700">
            Video Acquisition (OpenCV Webcam / RTSP / Upload) → YOLOv8n Person Detection (with optional tiled inference for small aerial targets) → ByteTrack Multi-Object Tracking → Consecutive-Frame Confirmation &amp; Cooldown Gate → Evidence Capture &amp; Location Resolution → SQLite Persistence → Asynchronous Twilio Alert Queue &amp; Real-Time WebSocket Dashboard.
          </p>
        </div>

        <div className="card space-y-2">
          <h2 className="text-xs font-bold uppercase tracking-wider text-amber-700">Known Limitations &amp; Safety</h2>
          <ul className="space-y-1.5 text-xs leading-relaxed text-slate-700">
            <li>Pre-trained COCO weights are general-purpose; aerial SAR accuracy is unverified until evaluated on aerial datasets (see Model Performance).</li>
            <li>Browser or device GPS represents the camera or operator position, not the exact ground coordinates of a distant person.</li>
            <li>Messaging delivery depends on internet connectivity, recipient opt-in, and provider webhook confirmation.</li>
            <li>This system is a prototype support tool — every detection requires human operator verification. No facial recognition is performed.</li>
          </ul>
        </div>

        <div className="card space-y-2">
          <h2 className="text-xs font-bold uppercase tracking-wider text-violet-700">Future Scope</h2>
          <ul className="space-y-1.5 text-xs leading-relaxed text-slate-700">
            <li>Fine-tuning on aerial SAR datasets such as VisDrone and HERIDAL using the included training scripts.</li>
            <li>Thermal / infrared imagery fusion for low-visibility and night search operations.</li>
            <li>Terrain-aware (DEM) and calibrated camera-gimbal target geolocation via MAVLink telemetry.</li>
            <li>Edge deployment on embedded GPU hardware (e.g. NVIDIA Jetson) with multi-drone coordination.</li>
          </ul>
        </div>
      </div>
    </Page>
  )
}
