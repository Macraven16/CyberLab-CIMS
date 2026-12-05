import { createContext, useContext, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { Gauge, FolderKanban, Archive, Link2, Microscope, BadgeCheck, ScrollText, LogOut, FlaskConical, ShieldOff, Briefcase, FileBarChart, Inbox, Scale } from 'lucide-react'
import { api, getSession, setSession } from './lib/api'
import { ErrorBoundary, Toaster } from './components/ui'
import Login from './pages/Login'
import CommandCentre from './pages/CommandCentre'
import Cases from './pages/Cases'
import CaseDetail from './pages/CaseDetail'
import Evidence from './pages/Evidence'
import Custody from './pages/Custody'
import Forensics from './pages/Forensics'
import Quality from './pages/Quality'
import Audit from './pages/Audit'
import Reports from './pages/Reports'
import { CourtRegister, CourtWorkspace } from './pages/CourtReports'
import Verify from './pages/Verify'
import Requests, { RequestDetail } from './pages/Requests'
import { BrandProvider, Emblem, useBrand } from './components/Brand'
import { LiveBadge, useLive } from './components/Live'

const AuthCtx = createContext(null)
export const useAuth = () => useContext(AuthCtx)

const ICONS = { command: Gauge, requests: Inbox, cases: FolderKanban, evidence: Archive, custody: Link2, forensics: Microscope, court: Scale, quality: BadgeCheck, audit: ScrollText }

function RoleSwitcher() {
  const { config, user, login } = useAuth()
  const nav = useNavigate()
  const [accounts, setAccounts] = useState([])
  useEffect(() => { if (config?.test_mode) api.get('/api/test/accounts').then(setAccounts).catch(() => {}) }, [config])
  if (!config?.test_mode) return null
  return (
    <div className="flex flex-wrap items-center gap-2 bg-amber-400 px-4 py-1.5 text-xs font-medium text-amber-950">
      <FlaskConical className="h-4 w-4" />
      <span className="font-bold tracking-wide">LOCAL TEST MODE</span>
      <span className="hidden sm:inline">· synthetic data only · mock PIN/MFA · disabled when TEST_MODE=false</span>
      {user && (
        <label className="ml-auto flex items-center gap-2">
          <span>Switch role:</span>
          <select className="rounded border border-amber-600 bg-amber-50 px-2 py-0.5 text-xs" value={user.email}
            onChange={async (e) => { login(await api.post('/api/test/switch', { email: e.target.value })); nav('/', { replace: true }) }}>
            {accounts.map((a) => <option key={a.email} value={a.email}>{a.badge_number} · {a.full_name} · {a.role_label}</option>)}
          </select>
        </label>
      )}
    </div>
  )
}

const navCls = ({ isActive }) => `flex shrink-0 items-center gap-2.5 rounded-md px-3 py-2 text-sm ${isActive ? 'bg-gold-400 font-medium text-navy-950' : 'hover:bg-navy-800 hover:text-white'}`

function Shell({ children }) {
  const { user, logout } = useAuth()
  const brand = useBrand()
  const { pathname } = useLocation()
  const live = useLive()
  useEffect(() => { document.getElementById('main-scroll')?.scrollTo(0, 0) }, [pathname])
  // Desktop: the window itself never scrolls. The sidebar is a fixed full-height column and only
  // <main> scrolls, so the logo, navigation and signed-in officer/Sign out stay in place.
  return (
    <div className="flex min-h-screen flex-col md:h-screen md:overflow-hidden">
      <RoleSwitcher />
      <div className="flex flex-1 flex-col md:min-h-0 md:flex-row">
        <aside className="flex shrink-0 flex-col bg-ink-900 text-slate-300 md:w-60 md:overflow-y-auto">
          <div className="flex items-center gap-3 border-b border-navy-800 px-4 py-4">
            <Emblem size={42} />
            <div className="min-w-0">
              <div className="text-sm font-semibold leading-tight text-white">{brand.org}</div>
              <div className="text-[11px] leading-tight text-gold-300">Cybercrime Unit Lab</div>
              <div className="text-[10px] uppercase tracking-wider text-slate-400">Case &amp; Evidence Mgmt</div>
            </div>
          </div>
          <nav className="flex gap-1 overflow-x-auto px-2 py-2 md:flex-col md:overflow-visible">
            {user.modules.map((m) => {
              const Icon = ICONS[m.key]
              return (
                <NavLink key={m.key} to={`/${m.key}`} className={navCls}>
                  <Icon className="h-4 w-4" />{m.label}
                </NavLink>
              )
            })}
            {(user.role === 'DES' || user.role === 'DEFR') && (
              <NavLink to="/my-cases" className={navCls}>
                <Briefcase className="h-4 w-4" />My Assigned Cases
              </NavLink>
            )}
            {user.role !== 'REQUESTER' && <NavLink to="/reports" className={navCls}><FileBarChart className="h-4 w-4" />Reports</NavLink>}
          </nav>
          <div className="mt-auto hidden border-t border-navy-800 p-4 md:block">
            <div className="mb-3"><LiveBadge live={live} /></div>
            <div className="text-sm font-medium text-white">{user.full_name}</div>
            <div className="text-xs text-slate-400">{user.role_label}</div>
            <div className="mt-0.5 font-mono text-xs text-gold-300">{user.badge_number}</div>
            <button onClick={logout} className="mt-3 flex items-center gap-1.5 text-xs text-slate-400 hover:text-white"><LogOut className="h-3.5 w-3.5" />Sign out</button>
          </div>
        </aside>
        <main id="main-scroll" className="min-w-0 flex-1 p-4 md:overflow-y-auto md:p-6">
          <ErrorBoundary resetKey={pathname}>{children}</ErrorBoundary>
        </main>
      </div>
      <Toaster />
    </div>
  )
}

function Forbidden({ module }) {
  return (
    <div className="mx-auto mt-16 max-w-md rounded-xl border border-rose-200 bg-white p-8 text-center shadow-sm">
      <ShieldOff className="mx-auto h-10 w-10 text-rose-500" />
      <h2 className="mt-3 text-lg font-semibold">403 — Forbidden</h2>
      <p className="mt-1 text-sm text-slate-500">Your role is not permitted to open the <b>{module}</b> module. This attempt has been recorded in the audit log.</p>
    </div>
  )
}

function Guard({ module, children }) {
  const { user } = useAuth()
  const ok = user.modules.some((m) => m.key === module)
  useEffect(() => {
    // Exercise the server-side check too, so a blocked URL visit is audited (TC-02)
    if (!ok) api.get(`/api/${module === 'forensics' ? 'forensics/files' : module === 'audit' ? 'audit/log' : module === 'quality' ? 'quality/certifications' : module === 'command' ? 'command/summary' : module === 'requests' ? 'requests' : 'cases'}`).catch(() => {})
  }, [ok, module])
  return ok ? children : <Forbidden module={module} />
}

function Home() {
  const { user } = useAuth()
  const first = user.role === 'DES' || user.role === 'DEFR' ? 'my-cases' : user.modules[0]?.key
  return <Navigate to={`/${first}`} replace />
}

export default function App() {
  const [session, setS] = useState(getSession())
  const [config, setConfig] = useState(null)
  useEffect(() => { api.get('/api/config').then(setConfig).catch(() => setConfig({ test_mode: false })) }, [])
  useEffect(() => {
    const out = () => setS(null)
    window.addEventListener('cims:logout', out)
    return () => window.removeEventListener('cims:logout', out)
  }, [])
  useEffect(() => { if (session) api.get('/api/auth/me').then((u) => { const s = { ...session, user: u }; setSession(s); setS(s) }).catch(() => {}) }, []) // refresh perms

  const login = (s) => { setSession(s); setS(s) }
  const logout = () => { setSession(null); setS(null) }
  const ctx = { user: session?.user, config, login, logout }

  return (
    <BrandProvider>
    <AuthCtx.Provider value={ctx}>
      <BrowserRouter>
        <Routes>
          {/* Public: courts, prosecutors and defence verify issued reports without an account */}
          <Route path="/verify" element={<Verify />} />
          <Route path="/verify/:number" element={<Verify />} />
          <Route path="*" element={!session ? (
            <><RoleSwitcher /><Login /></>
          ) : (
            <Shell>
              <KeyedRoutes key={session.user.id} />
            </Shell>
          )} />
        </Routes>
      </BrowserRouter>
    </AuthCtx.Provider>
    </BrandProvider>
  )
}

function KeyedRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/command" element={<Guard module="command"><CommandCentre /></Guard>} />
      <Route path="/cases" element={<Guard module="cases"><Cases /></Guard>} />
      <Route path="/my-cases" element={<Guard module="cases"><Cases mine /></Guard>} />
      <Route path="/cases/:id" element={<Guard module="cases"><CaseDetail /></Guard>} />
      <Route path="/evidence" element={<Guard module="evidence"><Evidence /></Guard>} />
      <Route path="/custody" element={<Guard module="custody"><Custody /></Guard>} />
      <Route path="/custody/:exhibitId" element={<Guard module="custody"><Custody /></Guard>} />
      <Route path="/forensics" element={<Guard module="forensics"><Forensics /></Guard>} />
      <Route path="/quality" element={<Guard module="quality"><Quality /></Guard>} />
      <Route path="/audit" element={<Guard module="audit"><Audit /></Guard>} />
      <Route path="/requests" element={<Guard module="requests"><Requests /></Guard>} />
      <Route path="/requests/:id" element={<Guard module="requests"><RequestDetail /></Guard>} />
      <Route path="/reports" element={<Reports />} />
      <Route path="/court" element={<Guard module="court"><CourtRegister /></Guard>} />
      <Route path="/court/:id" element={<Guard module="court"><CourtWorkspace /></Guard>} />
      <Route path="*" element={<Home />} />
    </Routes>
  )
}
