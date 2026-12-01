import { useState } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  Crosshair,
  FileVideo,
  History as HistoryIcon,
  Info,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Radio,
  Settings,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react'
import { AppProvider, useApp } from './services/context'
import { getAuth, setAuth } from './services/api'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Live from './pages/Live'
import Media from './pages/Media'
import RescueMap from './pages/RescueMap'
import History from './pages/History'
import SettingsPage from './pages/SettingsPage'
import Performance from './pages/Performance'
import About from './pages/About'

const NAV_GROUPS = [
  {
    label: 'Operations',
    items: [
      { to: '/', label: 'Dashboard', icon: LayoutDashboard },
      { to: '/live', label: 'Live Detection', icon: Radio },
      { to: '/media', label: 'Image & Video', icon: FileVideo },
      { to: '/map', label: 'Rescue Map', icon: MapPin },
    ],
  },
  {
    label: 'Records & Analytics',
    items: [
      { to: '/history', label: 'Detection History', icon: HistoryIcon },
      { to: '/performance', label: 'Model Performance', icon: Activity },
    ],
  },
  {
    label: 'System',
    items: [
      { to: '/settings', label: 'Operator Settings', icon: Settings },
      { to: '/about', label: 'About System', icon: Info },
    ],
  },
]

function Shell({ children }) {
  const { settings, live, warnings, sound, setSound, auth } = useApp()
  const [navOpen, setNavOpen] = useState(false)
  const nav = useNavigate()
  const location = useLocation()
  const demo = settings?.mode !== 'live'

  const currentItem = NAV_GROUPS.flatMap((g) => g.items).find((i) =>
    i.to === '/' ? location.pathname === '/' : location.pathname.startsWith(i.to)
  )

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-white">
      <div>
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md border border-emerald-200 bg-emerald-50 text-emerald-700">
              <Crosshair className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-900">AI Rescue Vision</div>
              <div className="text-[11px] font-medium text-emerald-700">SAR Vision Console</div>
            </div>
          </div>
          <button
            type="button"
            className="rounded p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-900 lg:hidden"
            onClick={() => setNavOpen(false)}
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="space-y-5 px-2.5 py-4">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <div className="mb-1.5 px-2.5 text-[10px] font-bold uppercase tracking-widest text-slate-400">
                {group.label}
              </div>
              <div className="space-y-0.5">
                {group.items.map(({ to, label, icon: Icon }) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={to === '/'}
                    onClick={() => setNavOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 rounded-md border-l-2 px-2.5 py-2 text-xs font-medium transition-colors ${
                        isActive
                          ? 'border-emerald-600 bg-emerald-50 font-semibold text-emerald-800'
                          : 'border-transparent text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{label}</span>
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>
      </div>

      <div className="space-y-3 border-t border-slate-200 p-3.5 text-xs">
        <div
          className={`flex items-center justify-between rounded-md border px-2.5 py-1.5 font-mono text-[11px] font-semibold ${
            demo
              ? 'border-violet-200 bg-violet-50 text-violet-700'
              : 'border-red-200 bg-red-50 text-red-700'
          }`}
        >
          <span>{demo ? 'MODE: DEMO' : 'MODE: LIVE'}</span>
          <span className={`h-1.5 w-1.5 rounded-full ${demo ? 'bg-violet-600' : 'bg-red-600'}`} />
        </div>

        {!demo && live && !live.live_alerts_enabled && (
          <div className="rounded border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] font-medium text-amber-800">
            Live alerts disarmed
          </div>
        )}

        <div className="flex items-center justify-between border-t border-slate-100 pt-2.5">
          <div className="min-w-0">
            <div className="truncate font-semibold text-slate-900">{auth?.username}</div>
            <div className="font-mono text-[10px] font-medium uppercase text-blue-700">{auth?.role}</div>
          </div>
          <button
            type="button"
            className="btn px-2.5 py-1.5 text-[11px]"
            onClick={() => {
              setAuth(null)
              nav('/login')
            }}
            title="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Sign out</span>
          </button>
        </div>
      </div>
    </div>
  )

  return (
    <div className="flex min-h-screen bg-white text-slate-900">
      <aside className="hidden w-60 shrink-0 border-r border-slate-200 bg-white lg:block">{sidebarContent}</aside>

      {navOpen && (
        <div className="fixed inset-0 z-[2500] flex lg:hidden">
          <div className="w-64 border-r border-slate-200 bg-white shadow-2xl">{sidebarContent}</div>
          <div className="flex-1 bg-slate-900/30" onClick={() => setNavOpen(false)} />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col bg-white">
        <header className="sticky top-0 z-30 flex h-12 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur-sm md:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="rounded p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
              onClick={() => setNavOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="text-xs font-medium text-slate-500">
              AI Rescue Vision <span className="mx-1.5 text-slate-300">/</span>
              <span className="font-semibold text-slate-900">{currentItem?.label || 'Console'}</span>
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            <span className="hidden text-[11px] text-slate-500 md:inline">
              Support prototype — human verification required for every detection
            </span>
            <button
              type="button"
              onClick={() => setSound(!sound)}
              className={`btn px-2.5 py-1 text-[11px] ${sound ? 'border-emerald-300 bg-emerald-50 text-emerald-800' : 'text-slate-600'}`}
              title={sound ? 'Mute alert audio' : 'Enable alert audio'}
            >
              {sound ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">{sound ? 'Audio On' : 'Audio Off'}</span>
            </button>
          </div>
        </header>

        {warnings.map((w) => (
          <div
            key={w}
            className="flex items-center gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs font-medium text-amber-800 md:px-6"
          >
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
            <span>{w}</span>
          </div>
        ))}

        <main className="min-w-0 flex-1 bg-white">{children}</main>
      </div>
    </div>
  )
}

function Protected({ children }) {
  if (!getAuth()) return <Navigate to="/login" replace />
  return (
    <AppProvider>
      <Shell>{children}</Shell>
    </AppProvider>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/" element={<Protected><Dashboard /></Protected>} />
      <Route path="/live" element={<Protected><Live /></Protected>} />
      <Route path="/media" element={<Protected><Media /></Protected>} />
      <Route path="/map" element={<Protected><RescueMap /></Protected>} />
      <Route path="/history" element={<Protected><History /></Protected>} />
      <Route path="/settings" element={<Protected><SettingsPage /></Protected>} />
      <Route path="/performance" element={<Protected><Performance /></Protected>} />
      <Route path="/about" element={<Protected><About /></Protected>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
