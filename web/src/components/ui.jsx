import { Component, useEffect, useRef, useState, useCallback } from 'react'
import { X, AlertTriangle, Loader2, ShieldAlert } from 'lucide-react'

const TONES = {
  slate: 'bg-slate-100 text-slate-700 ring-slate-200',
  sky: 'bg-sky-50 text-sky-700 ring-sky-200',
  emerald: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  amber: 'bg-amber-50 text-amber-800 ring-amber-200',
  rose: 'bg-rose-50 text-rose-700 ring-rose-200',
  violet: 'bg-violet-50 text-violet-700 ring-violet-200',
}

export function Badge({ tone = 'slate', children, className = '' }) {
  return <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]} ${className}`}>{children}</span>
}

export function Button({ variant = 'primary', size = 'md', className = '', loading, children, ...props }) {
  const v = {
    primary: 'bg-sky-600 text-white hover:bg-sky-700 disabled:bg-sky-300',
    dark: 'bg-slate-900 text-white hover:bg-slate-800 disabled:bg-slate-400',
    secondary: 'bg-white text-slate-700 ring-1 ring-inset ring-slate-300 hover:bg-slate-50 disabled:text-slate-400',
    danger: 'bg-rose-600 text-white hover:bg-rose-700 disabled:bg-rose-300',
    success: 'bg-emerald-600 text-white hover:bg-emerald-700 disabled:bg-emerald-300',
    ghost: 'text-slate-600 hover:bg-slate-100',
  }[variant]
  const s = size === 'sm' ? 'px-2.5 py-1 text-xs' : 'px-3.5 py-2 text-sm'
  return (
    <button className={`inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition disabled:cursor-not-allowed ${v} ${s} ${className}`} disabled={loading || props.disabled} {...props}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}{children}
    </button>
  )
}

export function Card({ title, actions, children, className = '', bodyClass = 'p-4' }) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white shadow-sm ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
          <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
          <div className="flex flex-wrap items-center gap-2">{actions}</div>
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  )
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}
      </div>
      <div className="flex flex-wrap gap-2">{actions}</div>
    </div>
  )
}

export function Modal({ open, onClose, title, children, wide }) {
  useEffect(() => {
    if (!open) return
    const k = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/50 p-4 pt-16" onMouseDown={onClose}>
      <div className={`w-full ${wide ? 'max-w-3xl' : 'max-w-lg'} rounded-xl bg-white shadow-2xl`} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <h2 className="font-semibold text-slate-900">{title}</h2>
          <button onClick={onClose} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600" aria-label="Close"><X className="h-5 w-5" /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  )
}

export function Field({ label, children, hint, className = '' }) {
  return (
    <label className={`block ${className}`}>
      <span className="label">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
    </label>
  )
}

const GATE_LABEL = {
  ISO17025_6_2: 'ISO/IEC 17025 Clause 6.2 — Personnel competence',
  ISO17025_6_4: 'ISO/IEC 17025 Clauses 6.4/6.5 — Equipment calibration',
  ISO17025_7_10: 'ISO/IEC 17025 Clauses 7.9–7.11 — Nonconforming work',
  ISO17025_IMPARTIALITY: 'ISO/IEC 17025 — Impartiality',
  CASE_LOCKED: 'Case locked',
  TEAM: 'Case team rule',
  REVIEW_INCOMPLETE: 'Peer review incomplete',
  REVIEW_LOCKED: 'Two-stage review lock',
  FORBIDDEN: 'Access denied (RBAC)',
  APPEND_ONLY: 'Immutable record',
  PIN_FAILED: 'Dual-party verification failed',
}

export function ErrorBanner({ error, onClose }) {
  if (!error) return null
  const gate = GATE_LABEL[error.code]
  const iso = error.code?.startsWith('ISO')
  return (
    <div className={`mb-4 flex gap-3 rounded-lg border p-3 text-sm ${iso ? 'border-rose-300 bg-rose-50 text-rose-900' : 'border-amber-300 bg-amber-50 text-amber-900'}`} role="alert">
      {iso ? <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" /> : <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />}
      <div className="flex-1">
        <div className="font-semibold">{gate || 'Action blocked'}{error.status ? ` · HTTP ${error.status}` : ''}</div>
        <div>{error.message}</div>
      </div>
      {onClose && <button onClick={onClose} className="self-start text-current opacity-60 hover:opacity-100"><X className="h-4 w-4" /></button>}
    </div>
  )
}

export function Empty({ children }) {
  return <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-400">{children}</div>
}

export function Spinner() {
  return <div className="flex justify-center p-10 text-slate-400"><Loader2 className="h-6 w-6 animate-spin" /></div>
}

/** Small data hook: const { data, error, loading, reload } = useApi(() => api.get(...), [deps]) */
export function useApi(fn, deps = []) {
  // `key` ties the loaded data to the deps it was fetched for. When deps change (e.g. navigating
  // from one exhibit or case to another), the old data is treated as stale on the very first render,
  // so pages show a spinner instead of reading fields from a null/previous result.
  const key = JSON.stringify(deps)
  const [state, set] = useState({ data: null, error: null, loading: true, key: null })
  const seq = useRef(0)
  const reload = useCallback(() => {
    const mine = ++seq.current                      // ignore responses from superseded requests
    set((s) => ({ ...s, loading: true }))
    return fn().then(
      (data) => { if (mine === seq.current) set({ data, error: null, loading: false, key }) },
      (error) => { if (mine === seq.current) set({ data: null, error, loading: false, key }) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  useEffect(() => { reload() }, [reload])
  // Live updates: when the shell detects a change anywhere in the lab (see LiveProvider), refetch quietly —
  // no spinner, and keep showing the current data if the refresh fails.
  useEffect(() => {
    const onChange = () => {
      const mine = ++seq.current
      fn().then((data) => { if (mine === seq.current) set({ data, error: null, loading: false, key }) }, () => {})
    }
    window.addEventListener('cims:changed', onChange)
    return () => window.removeEventListener('cims:changed', onChange)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  const stale = state.key !== key
  return { data: stale ? null : state.data, error: stale ? null : state.error, loading: stale || state.loading, reload }
}

/** Keeps one broken page from blanking the whole app: shows a recoverable error card instead. */
export class ErrorBoundary extends Component {
  constructor(props) { super(props); this.state = { error: null } }
  static getDerivedStateFromError(error) { return { error } }
  componentDidCatch(error, info) { console.error('Page error', error, info?.componentStack) }
  componentDidUpdate(prev) { if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null }) }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="mx-auto mt-16 max-w-lg rounded-xl border border-rose-200 bg-white p-6 text-center shadow-sm">
        <AlertTriangle className="mx-auto h-8 w-8 text-rose-500" />
        <h2 className="mt-2 font-semibold text-slate-900">This page hit an unexpected error</h2>
        <p className="mt-1 text-sm text-slate-500">The rest of the system is unaffected. Your data is safe.</p>
        <code className="mt-3 block break-all rounded bg-slate-50 p-2 text-left text-xs text-slate-500">{String(this.state.error?.message || this.state.error)}</code>
        <button onClick={() => window.location.reload()} className="mt-4 rounded-md bg-navy-900 px-4 py-2 text-sm font-medium text-white">Reload page</button>
      </div>
    )
  }
}

let toastFn = () => {}
export const toast = (msg, tone = 'emerald') => toastFn({ msg, tone, id: Math.random() })
export function Toaster() {
  const [items, setItems] = useState([])
  useEffect(() => {
    toastFn = (t) => { setItems((x) => [...x, t]); setTimeout(() => setItems((x) => x.filter((i) => i.id !== t.id)), 4000) }
  }, [])
  return (
    <div className="fixed bottom-4 right-4 z-[60] space-y-2">
      {items.map((t) => (
        <div key={t.id} className={`rounded-lg px-4 py-2.5 text-sm font-medium text-white shadow-lg ${t.tone === 'rose' ? 'bg-rose-600' : 'bg-emerald-600'}`}>{t.msg}</div>
      ))}
    </div>
  )
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="mb-4 flex flex-wrap gap-1 border-b border-slate-200">
      {tabs.map(([k, label]) => (
        <button key={k} onClick={() => onChange(k)}
          className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${value === k ? 'border-sky-600 text-sky-700' : 'border-transparent text-slate-500 hover:text-slate-800'}`}>
          {label}
        </button>
      ))}
    </div>
  )
}

export function StatusBadge({ status }) {
  const group = { Intake: 'amber', Queued: 'amber', 'Pending Reprocessing': 'amber', 'In Examination': 'sky', 'Peer Review': 'violet', Completed: 'emerald', Released: 'emerald' }[status] || 'slate'
  return <Badge tone={group}>{status}</Badge>
}
