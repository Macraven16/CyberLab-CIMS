import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, ArrowUpRight, Check, ChevronDown, Loader2, ShieldAlert } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../App'
import { Emblem, useBrand } from '../components/Brand'

/*
 * Login — adapted from the "Sentry Cybercrime Lab — Login" Figma design (node 2:2):
 * split screen, story panel with grid + terminal card on the left, secure sign-in on the right.
 * Recoloured to the Ghana Police Service palette: lime accent → GPS gold, near-black → GPS navy.
 */
const C = {
  storyBg: 'bg-[#071328]',     // left panel (design #091011)
  formBg: 'bg-[#0a1932]',      // right panel (design #0e1215)
  card: 'bg-[#0c1d3a]',        // terminal card (design #0b1917)
  input: 'bg-[#0d2142]',       // inputs (design #111e23)
  line: 'border-[#1f3a63]',    // borders (design #344348 / #30483f)
  grid: 'bg-[#2a4a7a]',        // grid lines (design #243a35 @22%)
  text: 'text-[#eef3fa]',      // primary text (design #edf4f0)
  muted: 'text-[#93a4bf]',     // secondary text (design #91a49e / #9ba8aa)
  gold: 'text-gold-400',       // accent text (design #c3f778)
}
const REMEMBER_KEY = 'cims.remember_email'

function Grid() {
  // decorative 48px investigation grid (design: 14 verticals × 17 horizontals, 22% opacity)
  return (
    <div aria-hidden className="pointer-events-none absolute inset-x-7 top-[110px] h-[760px] opacity-[0.22]"
      style={{ backgroundImage: 'linear-gradient(#2a4a7a 1px, transparent 1px), linear-gradient(90deg, #2a4a7a 1px, transparent 1px)', backgroundSize: '48px 48px' }} />
  )
}

function useSystemStatus() {
  const [ok, setOk] = useState(null)
  useEffect(() => {
    let live = true
    const check = () => fetch('/api/health').then((r) => r.ok && r.json()).then((d) => live && setOk(!!d?.ok)).catch(() => live && setOk(false))
    check()
    const t = setInterval(check, 30000)
    return () => { live = false; clearInterval(t) }
  }, [])
  return ok
}

function StoryPanel() {
  const brand = useBrand()
  const ok = useSystemStatus()
  return (
    <section className={`relative hidden min-h-full w-[700px] shrink-0 flex-col overflow-hidden px-16 pb-12 pt-14 lg:flex ${C.storyBg}`}>
      <Grid />
      {/* Brand header */}
      <div className="relative flex items-center gap-3">
        <span className="h-[29px] w-1 rounded-[1px] bg-gold-400" />
        <Emblem size={40} />
        <div className="leading-tight">
          <div className={`text-[19px] font-bold tracking-wide ${C.text}`}>{brand.org.toUpperCase()}</div>
          <div className={`font-plex text-[10px] font-medium tracking-[0.14em] ${C.gold}`}>CYBERCRIME UNIT LAB</div>
        </div>
      </div>

      {/* Access introduction */}
      <p className={`relative mt-[88px] font-plex text-xs font-medium tracking-wide ${C.gold}`}>DIGITAL FORENSICS &amp; INVESTIGATION</p>
      <h1 className={`relative mt-6 text-[58px] font-semibold leading-[1.25] ${C.text}`}>Follow the trail.<br />Uncover the truth.</h1>
      <p className={`relative mt-6 max-w-[555px] text-[17px] leading-[1.35] ${C.muted}`}>
        A secure workspace for cybercrime investigations.<br />Preserve digital evidence. Connect the facts.
      </p>

      {/* Live lab preview */}
      <div className={`relative mt-auto w-[572px] overflow-hidden rounded-xl border ${C.line} ${C.card}`}>
        <div className={`flex h-12 items-center border-b ${C.line} px-5`}>
          <span className="flex gap-[9px]">
            <span className="h-1.5 w-1.5 rounded-full bg-gold-400" />
            <span className="h-1.5 w-1.5 rounded-full bg-[#3b5a8a]" />
            <span className="h-1.5 w-1.5 rounded-full bg-[#3b5a8a]" />
          </span>
          <span className={`ml-7 font-plex text-[11px] ${C.muted}`}>gps-ccu / evidence workspace</span>
          <span className={`ml-auto font-plex text-[10px] ${C.gold}`}>●&nbsp;&nbsp;SECURE</span>
        </div>
        <div className="px-[23px] pb-6 pt-6">
          <p className={`whitespace-pre font-plex text-[13px] ${C.text}`}>~/cims  $ open --evidence-workspace</p>
          <div className={`mt-4 whitespace-pre font-plex text-xs leading-[1.85] ${C.muted}`}>
            <p>[ <span className="text-emerald-400">OK</span> ]  Evidence vault connected</p>
            <p>[ <span className="text-emerald-400">OK</span> ]  Chain-of-custody log enabled (SHA-256)</p>
            <p>[ <span className="text-emerald-400">OK</span> ]  Analysis environment isolated</p>
          </div>
          <div className={`mt-4 border-t ${C.line}`} />
          <div className="mt-5 flex items-start gap-6">
            <span className={`font-plex text-xl font-medium leading-none ${C.gold}`}>01</span>
            <div>
              <p className={`text-xs font-medium ${C.text}`}>Every artifact. A traceable history.</p>
              <p className={`mt-1 font-plex text-[9px] tracking-wide ${C.muted}`}>PRESERVE. ANALYZE. DOCUMENT.</p>
            </div>
          </div>
        </div>
      </div>
      <p className={`relative mt-8 whitespace-pre font-plex text-[10px] ${C.muted}`}>DIGITAL EVIDENCE    /    CHAIN OF CUSTODY    /    ISO/IEC 17025</p>

      {/* System footer */}
      <div className={`relative mt-[50px] border-t ${C.line} pt-6`}>
        <div className="flex items-center justify-between">
          <span className={`font-plex text-[11px] ${ok === false ? 'text-rose-400' : 'text-emerald-400'}`}>
            ●&nbsp;&nbsp;{ok === null ? 'Checking systems…' : ok ? 'All systems operational' : 'Service unavailable'}
          </span>
          <span className={`font-plex text-[10px] ${C.muted}`}>CIMS v1.0</span>
        </div>
      </div>
    </section>
  )
}

function DemoAccounts({ onPick }) {
  const { config } = useAuth()
  const [accounts, setAccounts] = useState([])
  const [open, setOpen] = useState(false)
  useEffect(() => { if (config?.test_mode) api.get('/api/test/accounts').then(setAccounts).catch(() => {}) }, [config])
  if (!config?.test_mode || !accounts.length) return null
  return (
    <div className={`mt-6 rounded-lg border border-dashed ${C.line}`}>
      <button type="button" onClick={() => setOpen(!open)} className={`flex w-full items-center justify-between px-4 py-3 text-left font-plex text-[11px] tracking-wide ${C.gold}`}>
        DEMO ACCOUNTS · TEST MODE <ChevronDown className={`h-4 w-4 transition ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className={`grid gap-1 border-t ${C.line} p-2`}>
          {accounts.map((a) => (
            <button type="button" key={a.email} onClick={() => onPick(a.email)}
              className="flex items-center justify-between rounded-md px-3 py-2 text-left text-[13px] hover:bg-white/5">
              <span className={C.text}>{a.full_name} <span className={C.muted}>· {a.role_label}</span></span>
              <span className="font-plex text-[11px] text-gold-300">{a.badge_number}</span>
            </button>
          ))}
          <p className={`px-3 pb-1 pt-1 text-[11px] ${C.muted}`}>Passwords and signing PINs are listed in README.md.</p>
        </div>
      )}
    </div>
  )
}

export default function Login() {
  const { login: setSessionAndUser } = useAuth()
  const navigate = useNavigate()
  // every sign-in starts on that officer's own home page, never on whatever URL the previous user left open
  const login = (s) => { setSessionAndUser(s); navigate('/', { replace: true }) }
  const brand = useBrand()
  const remembered = (() => { try { return localStorage.getItem(REMEMBER_KEY) || '' } catch { return '' } })()
  const [email, setEmail] = useState(remembered)
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [trusted, setTrusted] = useState(!!remembered)
  const [err, setErr] = useState(null)
  const [note, setNote] = useState(null)
  const [busy, setBusy] = useState(false)
  const info = (msg) => { setErr(null); setNote(msg) }   // a new notice replaces any earlier error

  const remember = (e) => { try { trusted ? localStorage.setItem(REMEMBER_KEY, e) : localStorage.removeItem(REMEMBER_KEY) } catch { /* ignore */ } }
  const submit = async (ev) => {
    ev.preventDefault(); setBusy(true); setErr(null); setNote(null)
    try { const s = await api.post('/api/auth/login', { email, password }); remember(email); login(s) } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  const pickDemo = async (demoEmail) => {
    setErr(null)
    try { login(await api.post('/api/test/switch', { email: demoEmail })) } catch (x) { setErr(x) }
  }
  const inputCls = `h-[54px] w-full rounded-lg border ${C.line} ${C.input} px-[15px] text-sm ${C.text} placeholder:text-[#6f84a6] outline-none transition focus:border-gold-400 focus:ring-2 focus:ring-gold-400/25`

  return (
    <div className={`flex min-h-[calc(100vh-32px)] ${C.formBg}`}>
      <StoryPanel />
      <section className={`relative flex min-h-full flex-1 flex-col border-l ${C.line} px-6 py-10 sm:px-16 lg:py-14`}>
        {/* Top bar: brand on small screens, access contact */}
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-2 lg:invisible">
            <Emblem size={32} />
            <span className={`text-sm font-semibold ${C.text}`}>{brand.short}</span>
          </div>
          <p className={`text-[13px] ${C.muted}`}>
            Need access?{' '}
            <button type="button" onClick={() => info('Accounts are created by the Lab Manager. Ask your Lab Manager or the Unit ICT desk to register you with your badge number.')}
              className={`inline-flex items-center gap-0.5 font-medium ${C.gold} hover:underline`}>Contact administrator <ArrowUpRight className="h-3.5 w-3.5" /></button>
          </p>
        </div>

        {/* Sign-in form */}
        <form onSubmit={submit} className="mx-auto my-auto w-full max-w-[412px] py-12">
          <p className={`font-plex text-[11px] font-medium tracking-wide ${C.gold}`}>RESTRICTED ACCESS</p>
          <h2 className={`mt-4 text-[38px] font-semibold leading-[1.4] ${C.text}`}>Secure sign in.</h2>
          <p className={`mt-1 text-[15px] ${C.muted}`}>Access your digital investigation workspace.</p>

          <button type="button" onClick={() => info('Agency single sign-on (Active Directory / Keycloak with FIDO2 keys) is enabled in the production lab deployment. In this local edition, sign in with your email and password.')}
            className={`mt-9 h-[52px] w-full rounded-lg border ${C.line} text-sm font-medium ${C.text} transition hover:border-gold-400/60 hover:bg-white/[0.03]`}>
            Continue with agency SSO
          </button>
          <div className="my-7 flex items-center gap-4">
            <span className={`h-px flex-1 border-t ${C.line}`} />
            <span className={`text-[11px] ${C.muted}`}>or use email</span>
            <span className={`h-px flex-1 border-t ${C.line}`} />
          </div>

          {(err || note) && (
            <div role="alert" className={`mb-5 flex gap-2.5 rounded-lg border px-3.5 py-3 text-[13px] ${err ? 'border-rose-500/40 bg-rose-500/10 text-rose-200' : 'border-gold-400/40 bg-gold-400/10 text-[#f3e3a8]'}`}>
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{err ? err.message : note}</span>
            </div>
          )}

          <label className="block">
            <span className={`text-[13px] font-medium ${C.text}`}>Work email address</span>
            <input className={`${inputCls} mt-2.5`} type="email" placeholder="name@police.gov.gh" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required />
          </label>
          <label className="mt-6 block">
            <span className={`text-[13px] font-medium ${C.text}`}>Password</span>
            <span className="relative mt-2.5 block">
              <input className={`${inputCls} pr-16`} type={show ? 'text' : 'password'} placeholder="Enter your password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
              <button type="button" onClick={() => setShow(!show)} className={`absolute right-4 top-1/2 -translate-y-1/2 text-xs font-medium ${C.muted} hover:text-gold-300`}>{show ? 'Hide' : 'Show'}</button>
            </span>
          </label>

          <div className="mt-6 flex items-center justify-between">
            <label className={`flex cursor-pointer items-center gap-2.5 text-[13px] ${C.muted}`}>
              <span className="relative inline-flex h-4 w-4">
                <input type="checkbox" checked={trusted} onChange={(e) => setTrusted(e.target.checked)}
                  className="peer h-4 w-4 cursor-pointer appearance-none rounded border border-[#5d7397] bg-transparent transition checked:border-gold-400 checked:bg-gold-400 focus:outline-none focus:ring-2 focus:ring-gold-400/40" />
                <Check className="pointer-events-none absolute inset-0 m-auto hidden h-3 w-3 text-navy-950 peer-checked:block" strokeWidth={3} />
              </span>
              This is a trusted device
            </label>
            <button type="button" onClick={() => info('Passwords are reset by the Lab Manager. Contact your Lab Manager with your badge number; the reset is recorded in the audit log.')}
              className={`text-[13px] font-medium ${C.gold} hover:underline`}>Forgot password?</button>
          </div>

          <button type="submit" disabled={busy}
            className="relative mt-8 flex h-[54px] w-full items-center justify-center rounded-lg bg-gold-400 text-sm font-semibold text-navy-950 transition hover:bg-gold-300 disabled:opacity-70">
            {busy ? <Loader2 className="h-5 w-5 animate-spin" /> : 'Access workspace'}
            <ArrowRight className="absolute right-5 h-5 w-5" />
          </button>
          <p className={`mt-6 text-center text-xs ${C.muted}`}>Authorized personnel only. Activity is logged.</p>

          <DemoAccounts onPick={pickDemo} />
        </form>

        {/* Footer */}
        <div className={`flex flex-wrap items-center justify-between gap-3 border-t ${C.line} pt-6 text-[11px] ${C.muted}`}>
          <span>© {new Date().getFullYear()} {brand.org} · Cybercrime Unit</span>
          <span className="flex gap-6">
            <Link to="/verify" className="hover:text-gold-300">Verify a report</Link>
            <span className="text-rose-300/80">Restricted</span>
          </span>
        </div>
      </section>
    </div>
  )
}
