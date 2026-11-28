import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Lock, LockOpen, CheckCircle2, XCircle, Plus, Wrench, ShieldAlert } from 'lucide-react'
import { api } from '../lib/api'
import { utc, titleCase, DISCIPLINES } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Card, Empty, ErrorBanner, Field, Modal, PageHeader, Spinner, Tabs, toast, useApi } from '../components/ui'

function Competence() {
  const { user } = useAuth()
  const { data, error, reload } = useApi(() => api.get('/api/quality/certifications'), [])
  const { data: users } = useApi(() => api.get('/api/users'), [])
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ user_id: '', discipline: 'mobile', name: '', issuer: '', issued_on: new Date().toISOString().slice(0, 10), expires_on: '' })
  const [err, setErr] = useState(null)
  const save = async () => { setErr(null); try { await api.post('/api/quality/certifications', f); toast('Certification recorded'); setOpen(false); reload() } catch (x) { setErr(x) } }
  if (error) return <ErrorBanner error={error} />
  if (!data) return <Spinner />
  return (
    <Card title="Personnel competence (Clause 6.2)" actions={user.perms.includes('quality.manage') && <Button size="sm" onClick={() => setOpen(true)}><Plus className="h-4 w-4" />Record certification</Button>} bodyClass="p-0 overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-100">
        <thead className="bg-slate-50"><tr><th className="th">Officer</th><th className="th">Discipline</th><th className="th">Certification</th><th className="th">Expires</th><th className="th">Status</th></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {data.map((c) => (
            <tr key={c.id} className={c.valid ? '' : 'bg-rose-50/50'}>
              <td className="td"><div className="font-medium">{c.full_name}</div><div className="font-mono text-xs text-slate-400">{c.badge_number}</div></td>
              <td className="td">{c.discipline}</td>
              <td className="td">{c.name}<div className="text-xs text-slate-400">{c.issuer}</div></td>
              <td className="td whitespace-nowrap">{c.expires_on}<div className="text-xs text-slate-400">{c.valid ? `${c.days_left} days left` : `${-c.days_left} days ago`}</div></td>
              <td className="td">{c.valid ? <Badge tone={c.days_left < 60 ? 'amber' : 'emerald'}>Valid</Badge> : <Badge tone="rose"><ShieldAlert className="h-3 w-3" />EXPIRED — blocked</Badge>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <Modal open={open} onClose={() => setOpen(false)} title="Record certification">
        <ErrorBanner error={err} />
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Officer" className="sm:col-span-2"><select className="input" value={f.user_id} onChange={(e) => setF({ ...f, user_id: e.target.value })}><option value="">Select…</option>{(users || []).map((u) => <option key={u.id} value={u.id}>{u.badge_number} · {u.full_name}</option>)}</select></Field>
          <Field label="Discipline"><select className="input" value={f.discipline} onChange={(e) => setF({ ...f, discipline: e.target.value })}>{DISCIPLINES.map((d) => <option key={d}>{d}</option>)}</select></Field>
          <Field label="Issuer"><input className="input" value={f.issuer} onChange={(e) => setF({ ...f, issuer: e.target.value })} /></Field>
          <Field label="Certification name" className="sm:col-span-2"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Issued on"><input type="date" className="input" value={f.issued_on} onChange={(e) => setF({ ...f, issued_on: e.target.value })} /></Field>
          <Field label="Expires on"><input type="date" className="input" value={f.expires_on} onChange={(e) => setF({ ...f, expires_on: e.target.value })} /></Field>
        </div>
        <div className="mt-4 flex justify-end"><Button onClick={save} disabled={!f.user_id || !f.name || !f.expires_on}>Save</Button></div>
      </Modal>
    </Card>
  )
}

function Equipment() {
  const { user } = useAuth()
  const { data, error, reload } = useApi(() => api.get('/api/quality/equipment'), [])
  const [cal, setCal] = useState(null)
  const today = new Date().toISOString().slice(0, 10)
  const [f, setF] = useState({ last_calibrated: today, calibration_due: '', notes: '' })
  const [err, setErr] = useState(null)
  const save = async () => { setErr(null); try { await api.post(`/api/quality/equipment/${cal.id}/calibrate`, f); toast(`${cal.asset_tag} recalibrated`); setCal(null); reload() } catch (x) { setErr(x) } }
  if (error) return <ErrorBanner error={error} />
  if (!data) return <Spinner />
  return (
    <Card title="Lab equipment calibration (Clauses 6.4 / 6.5)" bodyClass="p-0 overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-100">
        <thead className="bg-slate-50"><tr><th className="th">Asset</th><th className="th">Equipment</th><th className="th">Last calibrated</th><th className="th">Due</th><th className="th">Status</th><th className="th"></th></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {data.map((q) => (
            <tr key={q.id} className={q.usable ? '' : 'bg-rose-50/50'}>
              <td className="td font-mono text-xs font-medium">{q.asset_tag}</td>
              <td className="td">{q.name}<div className="text-xs text-slate-400">{q.make_model} · S/N {q.serial_number}</div></td>
              <td className="td">{q.last_calibrated}</td>
              <td className="td whitespace-nowrap">{q.calibration_due}<div className="text-xs text-slate-400">{q.days_left >= 0 ? `in ${q.days_left} days` : `${-q.days_left} days overdue`}</div></td>
              <td className="td">{q.usable ? <Badge tone={q.days_left <= 30 ? 'amber' : 'emerald'}>{q.days_left <= 30 ? 'Due soon' : 'In calibration'}</Badge> : <Badge tone="rose">EXPIRED — blocked for acquisitions</Badge>}</td>
              <td className="td">{user.perms.includes('quality.manage') && <Button size="sm" variant="secondary" onClick={() => { setCal(q); setF({ last_calibrated: today, calibration_due: '', notes: '' }) }}><Wrench className="h-3.5 w-3.5" />Calibrate</Button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <Modal open={!!cal} onClose={() => setCal(null)} title={`Record calibration — ${cal?.asset_tag}`}>
        <ErrorBanner error={err} />
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Calibrated on"><input type="date" className="input" value={f.last_calibrated} onChange={(e) => setF({ ...f, last_calibrated: e.target.value })} /></Field>
          <Field label="Next due"><input type="date" className="input" value={f.calibration_due} onChange={(e) => setF({ ...f, calibration_due: e.target.value })} /></Field>
          <Field label="Certificate / notes" className="sm:col-span-2"><input className="input" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
        </div>
        <div className="mt-4 flex justify-end"><Button onClick={save} disabled={!f.calibration_due}>Save calibration</Button></div>
      </Modal>
    </Card>
  )
}

function StagePanel({ title, review, locked, mine, onDecide }) {
  const [comments, setComments] = useState('')
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const decide = async (decision) => {
    setBusy(true); setErr(null)
    try { await onDecide(review.id, decision, comments); setComments('') } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  const tone = !review ? 'slate' : review.decision === 'approved' ? 'emerald' : review.decision === 'rejected' ? 'rose' : locked ? 'slate' : 'amber'
  return (
    <div className={`flex-1 rounded-xl border-2 p-4 ${tone === 'emerald' ? 'border-emerald-300 bg-emerald-50/40' : tone === 'rose' ? 'border-rose-300 bg-rose-50/40' : tone === 'amber' ? 'border-amber-300 bg-amber-50/40' : 'border-slate-200 bg-slate-50'}`}>
      <div className="flex items-center justify-between">
        <h4 className="font-semibold">{title}</h4>
        {review?.decision === 'approved' ? <Badge tone="emerald"><CheckCircle2 className="h-3 w-3" />Approved</Badge>
          : review?.decision === 'rejected' ? <Badge tone="rose"><XCircle className="h-3 w-3" />Rejected</Badge>
            : locked ? <Badge><Lock className="h-3 w-3" />Locked</Badge> : <Badge tone="amber"><LockOpen className="h-3 w-3" />Awaiting decision</Badge>}
      </div>
      {!review ? <p className="mt-2 text-sm text-slate-400">No reviewer assigned.</p> : (
        <>
          <p className="mt-1 text-sm text-slate-600">Reviewer: <b>{review.reviewer_name}</b> <span className="font-mono text-xs">{review.reviewer_badge}</span></p>
          {review.decided_at && <p className="mt-2 rounded bg-white p-2 text-sm italic text-slate-600">“{review.comments}” — {utc(review.decided_at)}</p>}
          {locked && review.decision === 'pending' && <p className="mt-2 text-sm text-slate-500">Unlocks once the Technical review is approved.</p>}
          {mine && !locked && review.decision === 'pending' && (
            <div className="mt-3 space-y-2">
              <ErrorBanner error={err} />
              <textarea className="input" rows={3} value={comments} onChange={(e) => setComments(e.target.value)} placeholder="Review findings / reasons…" />
              <div className="flex gap-2"><Button variant="success" loading={busy} disabled={comments.trim().length < 3} onClick={() => decide('approved')}>Approve</Button><Button variant="danger" disabled={busy || comments.trim().length < 3} onClick={() => decide('rejected')}>Reject</Button></div>
            </div>
          )}
        </>
      )}
    </div>
  )
}

function PeerReview() {
  const { user } = useAuth()
  const { data, error, reload } = useApi(() => api.get('/api/quality/reviews'), [])
  const [sel, setSel] = useState(null)
  const { data: notes } = useApi(() => (sel ? api.get(`/api/forensics/notes?case_id=${sel}`).catch(() => []) : Promise.resolve(null)), [sel])
  if (error) return <ErrorBanner error={error} />
  if (!data) return <Spinner />
  const byCase = {}
  // API orders pending first, then newest — so the first row seen per stage is the current one
  data.forEach((r) => { const c = (byCase[r.case_id] ||= { ...r, stages: {} }); if (!c.stages[r.stage]) c.stages[r.stage] = r })
  const cases = Object.values(byCase)
  const active = cases.find((c) => c.case_id === sel)
  const decide = async (id, decision, comments) => { await api.post(`/api/quality/reviews/${id}/decide`, { decision, comments }); toast(`Review ${decision}`); reload() }
  return (
    <div className="grid gap-5 xl:grid-cols-3">
      <Card title="Review queue" bodyClass="p-0">
        {!cases.length ? <div className="p-4"><Empty>No reviews.</Empty></div> : (
          <ul className="divide-y divide-slate-100">
            {cases.map((c) => {
              const pending = Object.values(c.stages).some((s) => s.decision === 'pending')
              return (
                <li key={c.case_id}>
                  <button onClick={() => setSel(c.case_id)} className={`w-full px-4 py-3 text-left hover:bg-slate-50 ${sel === c.case_id ? 'bg-sky-50' : ''}`}>
                    <div className="flex items-center justify-between"><span className="font-mono text-xs font-medium">{c.case_number}</span>{pending ? <Badge tone="amber">pending</Badge> : <Badge tone="emerald">done</Badge>}</div>
                    <div className="text-sm text-slate-700">{c.title}</div>
                    <div className="text-xs text-slate-400">Examiner: {c.examiner_name || '—'} · {c.case_status}</div>
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </Card>
      <div className="xl:col-span-2">
        {!active ? <Card><Empty>Select a case to open the two-stage review lock screen.</Empty></Card> : (
          <Card title={<span>Two-stage review — <Link to={`/cases/${active.case_id}`} className="font-mono text-sky-700 hover:underline">{active.case_number}</Link></span>}>
            <p className="mb-3 text-sm text-slate-600">{active.title} · examiner {active.examiner_name} · {active.discipline}</p>
            <div className="flex flex-col gap-3 md:flex-row">
              <StagePanel title="1 · Technical review" review={active.stages.technical} locked={false} mine={String(active.stages.technical?.reviewer_id) === String(user.id)} onDecide={decide} />
              <StagePanel title="2 · Administrative review" review={active.stages.administrative} locked={active.stages.technical?.decision !== 'approved'} mine={String(active.stages.administrative?.reviewer_id) === String(user.id)} onDecide={decide} />
            </div>
            <h4 className="mt-5 text-sm font-semibold text-slate-700">Examination record under review</h4>
            <ul className="mt-2 max-h-72 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
              {(notes || []).map((n) => <li key={n.id} className="p-2 text-sm"><span className="text-xs text-slate-400">{utc(n.created_at)} · {n.badge_number} · {titleCase(n.entry_type)}{n.equipment_tag ? ` · ${n.equipment_tag}` : ''}</span><div>{n.notes}</div></li>)}
              {notes && !notes.length && <li className="p-2 text-sm text-slate-400">No examination notes visible.</li>}
            </ul>
          </Card>
        )}
      </div>
    </div>
  )
}

function Ncw() {
  const { user } = useAuth()
  const { data, error, reload } = useApi(() => api.get('/api/quality/ncw'), [])
  const { data: cases } = useApi(() => (user.perms.includes('ncw.create') ? api.get('/api/cases') : Promise.resolve([])), [])
  const [open, setOpen] = useState(false)
  const [resolve, setResolve] = useState(null)
  const [f, setF] = useState({ case_id: '', title: '', description: '', clause: '7.10', severity: 'Major' })
  const [resolution, setResolution] = useState('')
  const [err, setErr] = useState(null)
  if (error) return <ErrorBanner error={error} />
  if (!data) return <Spinner />
  return (
    <Card title="Nonconforming work log (Clauses 7.9 – 7.11)" actions={user.perms.includes('ncw.create') && <Button size="sm" onClick={() => setOpen(true)}><Plus className="h-4 w-4" />Raise NCW</Button>} bodyClass="p-0">
      <ul className="divide-y divide-slate-100">
        {data.map((n) => (
          <li key={n.id} className="p-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={n.status === 'open' ? 'rose' : 'emerald'}>{n.status}</Badge><Badge>{n.severity}</Badge><Badge tone="violet">Clause {n.clause}</Badge>
              <span className="font-medium">{n.title}</span>
              <Link to={`/cases/${n.case_id}`} className="font-mono text-xs text-sky-700 hover:underline">{n.case_number}</Link>
              {n.exhibit_number && <span className="font-mono text-xs text-slate-400">{n.exhibit_number}</span>}
              {n.status === 'open' && user.perms.includes('ncw.resolve') && <Button size="sm" className="ml-auto" variant="secondary" onClick={() => { setResolve(n); setResolution('') }}>Resolve</Button>}
            </div>
            <p className="mt-1 text-sm text-slate-600">{n.description}</p>
            <p className="mt-1 text-xs text-slate-400">Raised by {n.raised_by_name} ({n.raised_by_badge}) {utc(n.raised_at)}{n.status === 'open' && ' · blocks case closure while open'}</p>
            {n.resolution && <p className="mt-1 text-sm text-emerald-800">Resolution: {n.resolution} — {n.resolved_by_name}, {utc(n.resolved_at)}</p>}
          </li>
        ))}
      </ul>
      <Modal open={open} onClose={() => setOpen(false)} title="Raise nonconforming work">
        <ErrorBanner error={err} />
        <div className="space-y-3">
          <Field label="Case"><select className="input" value={f.case_id} onChange={(e) => setF({ ...f, case_id: e.target.value })}><option value="">Select…</option>{(cases || []).map((c) => <option key={c.id} value={c.id}>{c.case_number} · {c.title}</option>)}</select></Field>
          <Field label="Title"><input className="input" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
          <Field label="Description"><textarea className="input" rows={3} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Clause"><select className="input" value={f.clause} onChange={(e) => setF({ ...f, clause: e.target.value })}>{['7.9', '7.10', '7.11', '6.2', '6.4', '7.5'].map((c) => <option key={c}>{c}</option>)}</select></Field>
            <Field label="Severity"><select className="input" value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value })}>{['Minor', 'Major', 'Critical'].map((c) => <option key={c}>{c}</option>)}</select></Field>
          </div>
          <div className="flex justify-end"><Button onClick={async () => { setErr(null); try { await api.post('/api/quality/ncw', f); toast('NCW raised'); setOpen(false); reload() } catch (x) { setErr(x) } }} disabled={!f.case_id || !f.title || !f.description}>Raise</Button></div>
        </div>
      </Modal>
      <Modal open={!!resolve} onClose={() => setResolve(null)} title={`Resolve NCW — ${resolve?.case_number}`}>
        <ErrorBanner error={err} />
        <Field label="Root cause & corrective action"><textarea className="input" rows={4} value={resolution} onChange={(e) => setResolution(e.target.value)} /></Field>
        <div className="mt-4 flex justify-end"><Button variant="success" disabled={resolution.trim().length < 5} onClick={async () => { setErr(null); try { await api.post(`/api/quality/ncw/${resolve.id}/resolve`, { resolution }); toast('NCW resolved — case closure unblocked'); setResolve(null); reload() } catch (x) { setErr(x) } }}>Resolve</Button></div>
      </Modal>
    </Card>
  )
}

export default function Quality() {
  const { user } = useAuth()
  const [params, setParams] = useSearchParams()
  const tab = ['competence', 'equipment', 'review', 'ncw'].includes(params.get('tab')) ? params.get('tab') : (user.role === 'REVIEWER' ? 'review' : 'competence')
  const setTab = (t) => setParams({ tab: t }, { replace: true })
  return (
    <div>
      <PageHeader title="Quality Management — ISO/IEC 17025" subtitle="Competence, calibration, two-stage peer review and nonconforming work. Gates are enforced by database triggers." />
      <Tabs value={tab} onChange={setTab} tabs={[['competence', 'Personnel competence'], ['equipment', 'Equipment calibration'], ['review', 'Peer review'], ['ncw', 'Nonconforming work']]} />
      {tab === 'competence' && <Competence />}
      {tab === 'equipment' && <Equipment />}
      {tab === 'review' && <PeerReview />}
      {tab === 'ncw' && <Ncw />}
    </div>
  )
}
