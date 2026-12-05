import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, Clock, Hourglass, ClipboardCheck, Wrench, Lock, RefreshCw, UserCog } from 'lucide-react'
import { api } from '../lib/api'
import { ago, utc, titleCase } from '../lib/fmt'
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Button, Card, ErrorBanner, Field, Modal, PageHeader, Spinner, StatusBadge, toast, useApi } from '../components/ui'

function Throughput() {
  const { data } = useApi(() => api.get('/api/analytics'), [])
  if (!data) return null
  const t = data.totals
  const stats = [['Cases on record', t.cases], ['Finished · last 12 months', t.finished_12m], ['Exhibits handled', t.exhibits],
    ['Custody events', t.custody_events], ['Examiner hours logged', Math.round(t.hours).toLocaleString()], ['Court reports issued', t.court_reports],
    ['Images on file', t.images], ['Avg turnaround', data.avg_turnaround_days != null ? `${data.avg_turnaround_days} d` : '—']]
  return (
    <Card className="mt-5" title="Laboratory throughput — last 12 months" actions={<Link to="/audit?tab=analytics" className="text-xs font-medium text-sky-700 hover:underline">Full analytics →</Link>}>
      <div className="grid gap-5 lg:grid-cols-[1fr_260px]">
        <div className="h-64">
          <ResponsiveContainer>
            <ComposedChart data={data.monthly} margin={{ top: 4, right: 8, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} tickLine={false} />
              <YAxis yAxisId="n" allowDecimals={false} tick={{ fontSize: 11 }} tickLine={false} axisLine={false} />
              <YAxis yAxisId="d" orientation="right" tick={{ fontSize: 11 }} tickLine={false} axisLine={false} unit="d" />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar yAxisId="n" dataKey="received" name="Cases received" fill="#1f4380" radius={[3, 3, 0, 0]} />
              <Bar yAxisId="n" dataKey="finished" name="Cases finished" fill="#c9a227" radius={[3, 3, 0, 0]} />
              <Line yAxisId="d" type="monotone" dataKey="avg_days" name="Avg turnaround (days)" stroke="#059669" strokeWidth={2} dot={{ r: 3 }} connectNulls />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <dl className="grid grid-cols-2 gap-2 self-start">
          {stats.map(([l, v]) => (
            <div key={l} className="rounded-lg bg-slate-50 px-3 py-2">
              <dt className="text-[11px] leading-tight text-slate-500">{l}</dt>
              <dd className="text-lg font-semibold tabular-nums text-navy-900">{v}</dd>
            </div>
          ))}
        </dl>
      </div>
    </Card>
  )
}

function Kpi({ icon: Icon, label, value, tone, sub, to }) {
  const c = { emerald: 'text-emerald-600 bg-emerald-50', sky: 'text-sky-600 bg-sky-50', amber: 'text-amber-600 bg-amber-50', violet: 'text-violet-600 bg-violet-50', rose: 'text-rose-600 bg-rose-50', slate: 'text-slate-600 bg-slate-100' }[tone]
  return (
    <Link to={to} title={`Open ${label}`} className="group block rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition hover:-translate-y-0.5 hover:border-gold-400 hover:shadow-md focus:outline-none focus:ring-2 focus:ring-gold-400">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</span>
        <span className={`rounded-lg p-1.5 ${c}`}><Icon className="h-4 w-4" /></span>
      </div>
      <div className="mt-2 text-3xl font-semibold tabular-nums text-slate-900">{value ?? '—'}</div>
      <div className="mt-0.5 flex items-center justify-between text-xs text-slate-500">
        <span>{sub}</span>
        <span className="font-medium text-sky-700 opacity-0 transition group-hover:opacity-100">View →</span>
      </div>
    </Link>
  )
}

export function ReassignModal({ open, onClose, caseRow, onDone }) {
  const { data: officers } = useApi(() => api.get('/api/users'), [])
  const [newUser, setNewUser] = useState('')
  const [reason, setReason] = useState('')
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  if (!caseRow) return null
  const candidates = (officers || []).filter((o) => ['DES', 'DEFR'].includes(o.role) && String(o.id) !== String(caseRow.lead_id))
  const submit = async () => {
    setBusy(true); setErr(null)
    try {
      await api.post(`/api/cases/${caseRow.id || caseRow.case_id}/reassign`, { new_user_id: newUser, reason })
      toast(`${caseRow.case_number} reassigned`); onDone?.(); onClose()
      setNewUser(''); setReason('')
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={`Reassign lead officer — ${caseRow.case_number}`}>
      <ErrorBanner error={err} />
      <div className="space-y-4">
        <div className="rounded-lg bg-slate-50 p-3 text-sm">
          <div className="font-medium">{caseRow.title}</div>
          <div className="text-slate-500">Current lead: {caseRow.lead_name ? `${caseRow.lead_name} (${caseRow.lead_badge})` : 'Unassigned'} · discipline: {caseRow.discipline}</div>
        </div>
        <Field label="New lead officer">
          <select className="input" value={newUser} onChange={(e) => setNewUser(e.target.value)}>
            <option value="">Select officer…</option>
            {candidates.map((o) => {
              const certs = o.certifications.filter((c) => c.discipline === caseRow.discipline)
              const valid = certs.some((c) => c.valid)
              const note = o.role === 'DES' ? (valid ? '✓ certified' : certs.length ? '⚠ cert EXPIRED' : '⚠ no cert') : ''
              return <option key={o.id} value={o.id}>{o.badge_number} · {o.full_name} · {o.role} {note}</option>
            })}
          </select>
        </Field>
        <Field label="Reason for reassignment (mandatory, audited)">
          <textarea className="input" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Workload balancing; examiner on leave…" />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} loading={busy} disabled={!newUser || reason.trim().length < 5}>Reassign</Button>
        </div>
      </div>
    </Modal>
  )
}

export default function CommandCentre() {
  const { data, error, loading, reload } = useApi(() => api.get('/api/command/summary'), [])
  const { data: queue } = useApi(() => api.get('/api/forensics/reprocessing'), [])
  const [reassign, setReassign] = useState(null)
  if (loading && !data) return <Spinner />
  if (error) return <ErrorBanner error={error} />
  const k = data.kpis

  return (
    <div>
      <PageHeader title="Command Centre" subtitle="Lab Manager oversight — live case status, officer roster and compliance alerts"
        actions={<Button variant="secondary" onClick={reload}><RefreshCw className="h-4 w-4" />Refresh</Button>} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
        <Kpi to="/cases?group=Finished" icon={CheckCircle2} label="Finished" value={k.Finished} tone="emerald" sub="Completed / Released" />
        <Kpi to="/cases?group=Ongoing" icon={Clock} label="Ongoing" value={k.Ongoing} tone="sky" sub="In Examination / Peer Review" />
        <Kpi to="/cases?group=Pending" icon={Hourglass} label="Pending" value={k.Pending} tone="amber" sub="Intake / Queued / Reprocessing" />
        <Kpi to="/quality?tab=review" icon={ClipboardCheck} label="Pending reviews" value={k.PendingPeerReviews} tone="violet" sub="Technical + administrative" />
        <Kpi to="/quality?tab=equipment" icon={Wrench} label="Calibrations" value={k.ExpiringCalibrations} tone={k.ExpiredCalibrations ? 'rose' : 'amber'} sub={`${k.ExpiredCalibrations} expired · due ≤ 30 days`} />
        <Kpi to="/forensics?tab=queue" icon={Lock} label="Reprocessing queue" value={k.ReprocessingQueue} tone="slate" sub="Encrypted / locked devices" />
      </div>

      <Throughput />

      {data.stale_cases.length > 0 && (
        <div className="mt-5 rounded-xl border border-amber-300 bg-amber-50 p-4">
          <div className="flex items-center gap-2 font-semibold text-amber-900"><AlertTriangle className="h-5 w-5" />Stale case alert — {data.stale_cases.length} ongoing case(s) with no work-log update in over {data.stale_days} days</div>
          <div className="mt-2 grid gap-2 md:grid-cols-2">
            {data.stale_cases.map((c) => (
              <div key={c.id} className="flex items-center justify-between rounded-lg bg-white px-3 py-2 text-sm ring-1 ring-amber-200">
                <div>
                  <Link to={`/cases/${c.id}`} className="font-mono font-medium text-sky-700 hover:underline">{c.case_number}</Link>
                  <span className="ml-2 text-slate-600">{c.lead_name} ({c.lead_badge})</span>
                  <div className="text-xs text-amber-700">Last update {ago(c.last_log_at)} · {utc(c.last_log_at)}</div>
                </div>
                <Button size="sm" variant="secondary" onClick={() => setReassign(c)}><UserCog className="h-3.5 w-3.5" />Reassign</Button>
              </div>
            ))}
          </div>
        </div>
      )}
      {k.OpenNCW > 0 && (
        <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-800">
          <b>{k.OpenNCW}</b> open nonconforming work record(s) are blocking case closure. <Link to="/quality" className="font-medium underline">Review in Quality →</Link>
        </div>
      )}

      <Card className="mt-5" title="Officer Assignment Roster" bodyClass="overflow-x-auto">
        <table className="min-w-full divide-y divide-slate-100">
          <thead className="bg-slate-50"><tr>
            <th className="th">Officer</th><th className="th">Assigned cases</th><th className="th">Pending</th><th className="th">Ongoing</th><th className="th">Finished</th><th className="th">Latest work log</th>
          </tr></thead>
          <tbody className="divide-y divide-slate-100">
            {data.roster.map((o) => (
              <tr key={o.id}>
                <td className="td whitespace-nowrap">
                  <div className="font-medium text-slate-900">{o.full_name}</div>
                  <div className="font-mono text-xs text-slate-500">{o.badge_number} · {o.role}</div>
                </td>
                <td className="td">
                  <div className="flex flex-col gap-1.5">
                    {o.cases.length === 0 && <span className="text-slate-400">No active assignments</span>}
                    {o.cases.map((c) => (
                      <div key={c.case_id + c.assignment} className="flex flex-wrap items-center gap-1.5">
                        <Link to={`/cases/${c.case_id}`} className="font-mono text-xs font-medium text-sky-700 hover:underline">{c.case_number}</Link>
                        <Badge tone={c.assignment === 'lead' ? 'sky' : 'slate'}>{c.assignment === 'lead' ? 'Lead' : 'Supporting'}</Badge>
                        <StatusBadge status={c.status} />
                        {c.stale && <Badge tone="amber"><AlertTriangle className="h-3 w-3" />stale</Badge>}
                        {c.assignment === 'lead' && c.group !== 'Finished' && (
                          <button className="text-xs text-slate-400 hover:text-sky-700" onClick={() => setReassign({ id: c.case_id, case_number: c.case_number, title: c.title, lead_id: o.id, lead_name: o.full_name, lead_badge: o.badge_number, discipline: c.discipline })}>reassign</button>
                        )}
                      </div>
                    ))}
                  </div>
                </td>
                <td className="td tabular-nums">{o.counts.Pending}</td>
                <td className="td tabular-nums">{o.counts.Ongoing}</td>
                <td className="td tabular-nums">{o.counts.Finished}</td>
                <td className="td whitespace-nowrap">
                  <div>{ago(o.latest_log)}</div><div className="text-xs text-slate-400">{utc(o.latest_log)}</div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Card title="Latest officer work logs">
          <ul className="divide-y divide-slate-100">
            {data.recent_logs.map((w) => (
              <li key={w.id} className="py-2 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs text-sky-700">{w.case_number}</span>
                  <Badge>{titleCase(w.entry_type)}</Badge>
                  <span className="font-mono text-xs text-slate-500">{w.badge_number}</span>
                  <span className="ml-auto text-xs text-slate-400">{utc(w.created_at)} · {Number(w.hours)} h</span>
                </div>
                <div className="mt-0.5 text-slate-600">{w.notes}</div>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Encrypted / locked device reprocessing queue">
          {(queue || []).length === 0 ? <div className="text-sm text-slate-400">Queue is empty.</div> : (
            <ul className="divide-y divide-slate-100">
              {queue.map((q) => (
                <li key={q.id} className="flex items-center justify-between py-2 text-sm">
                  <div><span className="font-mono text-xs">{q.exhibit_number}</span> <span className="text-slate-600">{q.make} {q.model}</span></div>
                  <Badge tone={q.reprocessing_status === 'unlocked' ? 'emerald' : q.reprocessing_status === 'failed' ? 'rose' : 'amber'}>{titleCase(q.reprocessing_status)}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <ReassignModal open={!!reassign} caseRow={reassign} onClose={() => setReassign(null)} onDone={reload} />
    </div>
  )
}
