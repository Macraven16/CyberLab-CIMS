import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { useAuth } from '../App'
import { Button, ErrorBanner, Field } from '../components/ui'
import { Emblem, useBrand } from '../components/Brand'

export default function Login() {
  const { login, config } = useAuth()
  const brand = useBrand()
  const [email, setEmail] = useState('manager@cyberlab.local')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const [accounts, setAccounts] = useState([])
  useEffect(() => { if (config?.test_mode) api.get('/api/test/accounts').then(setAccounts).catch(() => {}) }, [config])

  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    try { login(await api.post('/api/auth/login', { email, password })) } catch (x) { setErr(x) } finally { setBusy(false) }
  }

  return (
    <div className="grid min-h-[calc(100vh-32px)] place-items-center bg-navy-950 p-4">
      <div className="w-full max-w-4xl overflow-hidden rounded-2xl bg-white shadow-2xl md:grid md:grid-cols-2">
        <div className="border-b-4 border-gold-400 bg-gradient-to-br from-navy-800 to-navy-950 p-8 text-white md:border-b-0 md:border-r-4">
          <Emblem size={72} />
          <h1 className="mt-4 text-2xl font-semibold">{brand.org}</h1>
          <p className="text-base font-medium text-gold-300">Cybercrime Unit — Digital Forensics Lab</p>
          <p className="mt-2 text-sm text-slate-300">Case Investigation &amp; Evidence Management System</p>
          <ul className="mt-6 space-y-2 text-sm text-slate-200">
            <li>• Append-only Chain of Custody with SHA-256 hash chaining</li>
            <li>• ISO/IEC 17025 competence, calibration &amp; review gates</li>
            <li>• ISO/IEC 27037 handling workflows</li>
            <li>• Role-based least-privilege access</li>
          </ul>
          <p className="mt-8 text-[11px] font-semibold uppercase tracking-wider text-rose-300">{brand.classification}</p>
        </div>
        <form onSubmit={submit} className="space-y-4 p-8">
          <h2 className="text-lg font-semibold">Sign in</h2>
          <ErrorBanner error={err} />
          <Field label="Email"><input className="input" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" /></Field>
          <Field label="Password"><input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></Field>
          <Button type="submit" className="w-full" loading={busy}>Sign in</Button>
          {config?.test_mode && accounts.length > 0 && (
            <div className="border-t border-slate-100 pt-4">
              <div className="label">Test Mode — one-click persona login</div>
              <div className="grid gap-1.5">
                {accounts.map((a) => (
                  <button type="button" key={a.email}
                    onClick={async () => { try { login(await api.post('/api/test/switch', { email: a.email })) } catch (x) { setErr(x) } }}
                    className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-1.5 text-left text-sm hover:border-sky-400 hover:bg-sky-50">
                    <span><span className="font-medium">{a.full_name}</span> <span className="text-slate-400">· {a.role_label}</span></span>
                    <span className="font-mono text-xs text-slate-500">{a.badge_number}</span>
                  </button>
                ))}
              </div>
              <p className="mt-2 text-xs text-slate-400">Password and handoff PINs for each persona are listed in README.md.</p>
            </div>
          )}
        </form>
      </div>
    </div>
  )
}
