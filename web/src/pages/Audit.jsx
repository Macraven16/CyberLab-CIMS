import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ShieldCheck, DatabaseZap, Lock } from 'lucide-react'
import { api, qs } from '../lib/api'
import { utc, titleCase } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Card, ErrorBanner, Field, PageHeader, Spinner, Tabs, useApi } from '../components/ui'

const OUTCOME_TONE = { success: 'emerald', denied: 'rose', blocked: 'amber', tamper_detected: 'rose' }
const PALETTE = ['#0284c7', '#7c3aed', '#059669', '#d97706', '#e11d48', '#475569', '#0891b2', '#65a30d']

function AuditLog() {
  const [action, setAction] = useState('')
  const [outcome, setOutcome] = useState('')
  const { data, error } = useApi(() => api.get(`/api/audit/log${qs({ action, outcome })}`), [action, outcome])
  return (
    <Card title="Immutable system audit log" actions={<>
      <input className="input w-44" placeholder="Filter action…" value={action} onChange={(e) => setAction(e.target.value)} />
      <select className="input w-36" value={outcome} onChange={(e) => setOutcome(e.target.value)}><option value="">All outcomes</option>{Object.keys(OUTCOME_TONE).map((o) => <option key={o}>{o}</option>)}</select>
    </>} bodyClass="p-0 overflow-x-auto">
      {error ? <div className="p-4"><ErrorBanner error={error} /></div> : !data ? <Spinner /> : (
        <table className="min-w-full divide-y divide-slate-100">
          <thead className="bg-slate-50"><tr><th className="th">#</th><th className="th">UTC</th><th className="th">Actor</th><th className="th">Action</th><th className="th">Outcome</th><th className="th">Detail</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {data.map((a) => (
              <tr key={a.id}>
                <td className="td font-mono text-xs text-slate-400">{a.id}</td>
                <td className="td whitespace-nowrap text-xs">{utc(a.at)}</td>
                <td className="td whitespace-nowrap">{a.full_name || 'system'}<div className="font-mono text-xs text-slate-400">{a.badge_number} {a.role}</div></td>
                <td className="td font-mono text-xs">{a.action}{a.entity_type && <div className="text-slate-400">{a.entity_type}</div>}</td>
                <td className="td"><Badge tone={OUTCOME_TONE[a.outcome] || 'slate'}>{a.outcome}</Badge></td>
                <td className="td max-w-md"><code className="block break-all text-[11px] text-slate-500">{JSON.stringify(a.detail)}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="flex items-center gap-1.5 border-t border-slate-100 p-3 text-xs text-slate-500"><Lock className="h-3.5 w-3.5" />audit_log rejects UPDATE/DELETE/TRUNCATE via revoked privileges and BEFORE triggers.</div>
    </Card>
  )
}

function WorkTrail() {
  const { data, error } = useApi(() => api.get('/api/audit/worklogs'), [])
  if (error) return <ErrorBanner error={error} />
  if (!data) return <Spinner />
  return (
    <Card title="Officer work-log trail (append-only)" bodyClass="p-0 overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-100">
        <thead className="bg-slate-50"><tr><th className="th">UTC</th><th className="th">Badge</th><th className="th">Case</th><th className="th">Type</th><th className="th">Hours</th><th className="th">Notes</th></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {data.map((w) => (
            <tr key={w.id}><td className="td whitespace-nowrap text-xs">{utc(w.created_at)}</td><td className="td whitespace-nowrap font-mono text-xs">{w.badge_number}<div className="font-sans text-slate-400">{w.full_name}</div></td>
              <td className="td font-mono text-xs">{w.case_number}</td><td className="td"><Badge>{titleCase(w.entry_type)}</Badge></td><td className="td tabular-nums">{Number(w.hours)}</td><td className="td">{w.notes}</td></tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

function Integrity() {
  const { config } = useAuth()
  const [res, setRes] = useState(null)
  const [probe, setProbe] = useState(null)
  const [busy, setBusy] = useState(false)
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card title="Chain-of-custody hash verification">
        <Button onClick={async () => { setBusy(true); try { setRes(await api.post('/api/custody/verify-all')) } finally { setBusy(false) } }} loading={busy}><ShieldCheck className="h-4 w-4" />Verify every custody row</Button>
        {res && (
          <div className={`mt-4 rounded-lg p-3 text-sm ${res.verified ? 'bg-emerald-50 text-emerald-900' : 'bg-rose-50 text-rose-900'}`}>
            <div className="text-base font-semibold">{res.verified ? 'Chain Verified' : 'Tamper Detected'}</div>
            {res.exhibits_checked} exhibits · {res.rows_checked} rows recomputed with SHA-256
            {!res.verified && <div className="mt-1">Failing exhibits: {res.results.filter((r) => !r.verified).map((r) => r.exhibit_number).join(', ')}</div>}
          </div>
        )}
      </Card>
      {config?.test_mode && (
        <Card title="TC-06 immutability probe (test mode)">
          <p className="text-sm text-slate-600">Attempts UPDATE, DELETE and TRUNCATE on <code>chain_of_custody</code> using the application's own database role.</p>
          <Button className="mt-3" variant="dark" onClick={async () => setProbe(await api.post('/api/test/immutability-probe'))}><DatabaseZap className="h-4 w-4" />Run probe</Button>
          {probe && (
            <ul className="mt-3 space-y-2 text-sm">
              {probe.results.map((r) => (
                <li key={r.operation} className={`rounded p-2 ${r.rejected ? 'bg-emerald-50' : 'bg-rose-50'}`}>
                  <b>{r.operation}</b> as <code>{r.db_user}</code> → {r.rejected ? <Badge tone="emerald">rejected</Badge> : <Badge tone="rose">ALLOWED</Badge>}
                  {r.error && <div className="mt-1 font-mono text-[11px] text-slate-600">{r.sqlstate} {r.error}</div>}
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </div>
  )
}

function Analytics() {
  const { data, error } = useApi(() => api.get('/api/analytics'), [])
  if (error) return <ErrorBanner error={error} />
  if (!data) return <Spinner />
  const ax = { tick: { fontSize: 11 }, tickLine: false }
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card title="Cases received vs finished — last 12 months" className="lg:col-span-2">
        <div className="h-64"><ResponsiveContainer><BarChart data={data.monthly}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="label" {...ax} /><YAxis allowDecimals={false} {...ax} /><Tooltip /><Legend wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="received" name="Received" fill="#1f4380" radius={[3, 3, 0, 0]} /><Bar dataKey="finished" name="Finished" fill="#c9a227" radius={[3, 3, 0, 0]} /><Bar dataKey="exhibits" name="Exhibits received" fill="#94a3b8" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer></div>
      </Card>
      <Card title={`Average turnaround by month (days) · overall ${data.avg_turnaround_days ?? '—'}`}>
        <div className="h-64"><ResponsiveContainer><LineChart data={data.monthly}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="label" {...ax} /><YAxis {...ax} unit="d" /><Tooltip /><Line type="monotone" dataKey="avg_days" name="avg days" stroke="#059669" strokeWidth={2} dot={{ r: 3 }} connectNulls /></LineChart></ResponsiveContainer></div>
      </Card>
      <Card title="Cases and turnaround by discipline">
        <div className="h-64"><ResponsiveContainer><BarChart data={data.by_discipline}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="discipline" {...ax} /><YAxis yAxisId="n" allowDecimals={false} {...ax} /><YAxis yAxisId="d" orientation="right" {...ax} unit="d" /><Tooltip /><Legend wrapperStyle={{ fontSize: 12 }} />
          <Bar yAxisId="n" dataKey="cases" name="cases" fill="#1f4380" radius={[3, 3, 0, 0]} /><Bar yAxisId="d" dataKey="avg_days" name="avg turnaround (days)" fill="#c9a227" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer></div>
      </Card>
      <Card title="Device category breakdown">
        <div className="h-64"><ResponsiveContainer><BarChart data={data.devices} layout="vertical" margin={{ left: 20 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" allowDecimals={false} {...ax} /><YAxis type="category" dataKey="category" {...ax} width={90} /><Tooltip /><Bar dataKey="n" name="exhibits" radius={[0, 4, 4, 0]}>{data.devices.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}</Bar></BarChart></ResponsiveContainer></div>
      </Card>
      <Card title="Requesting agencies (cases)">
        <div className="h-64"><ResponsiveContainer><BarChart data={data.agencies} layout="vertical" margin={{ left: 40 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" allowDecimals={false} {...ax} /><YAxis type="category" dataKey="agency" tick={{ fontSize: 10 }} width={150} /><Tooltip /><Bar dataKey="n" name="cases" fill="#1f4380" radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer></div>
      </Card>
      <Card title="Examiner workload (hours all-time / last 30 days / active cases)" className="lg:col-span-2">
        <div className="h-64"><ResponsiveContainer><BarChart data={data.workload}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="badge_number" {...ax} /><YAxis yAxisId="h" {...ax} /><YAxis yAxisId="c" orientation="right" allowDecimals={false} {...ax} /><Tooltip /><Legend wrapperStyle={{ fontSize: 12 }} />
          <Bar yAxisId="h" dataKey="hours" name="hours logged" fill="#7c3aed" radius={[4, 4, 0, 0]} /><Bar yAxisId="h" dataKey="hours_30d" name="hours · last 30 days" fill="#0891b2" radius={[4, 4, 0, 0]} /><Bar yAxisId="c" dataKey="active_cases" name="active cases" fill="#059669" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div>
      </Card>
    </div>
  )
}

export default function Audit() {
  const { user } = useAuth()
  const canAudit = user.perms.includes('audit.read')
  const [params, setParams] = useSearchParams()
  const tabKeys = canAudit ? ['log', 'trail', 'integrity', 'analytics'] : ['analytics']
  const tab = tabKeys.includes(params.get('tab')) ? params.get('tab') : tabKeys[0]
  const setTab = (t) => setParams({ tab: t }, { replace: true })
  const tabs = [...(canAudit ? [['log', 'Audit log'], ['trail', 'Work-log trail'], ['integrity', 'Hash-chain verification']] : []), ['analytics', 'Analytics']]
  return (
    <div>
      <PageHeader title="Audit & Analytics" subtitle={user.role === 'AUDITOR' ? 'Read-only auditor view — you cannot create or edit records' : 'Immutable trails, integrity checks and lab performance'} />
      <Tabs value={tab} onChange={setTab} tabs={tabs} />
      {tab === 'log' && <AuditLog />}
      {tab === 'trail' && <WorkTrail />}
      {tab === 'integrity' && <Integrity />}
      {tab === 'analytics' && <Analytics />}
    </div>
  )
}
