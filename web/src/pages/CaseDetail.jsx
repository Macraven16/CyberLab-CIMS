import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Clock, Lock, Plus, Send, ShieldAlert, Trash2, UserCog, UserPlus, UserMinus, History, FileText, Scale } from 'lucide-react'
import { api } from '../lib/api'
import { utc, ago, titleCase, ENTITY_TYPES } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Card, Empty, ErrorBanner, Field, Modal, PageHeader, Spinner, StatusBadge, toast, useApi } from '../components/ui'
import { ReassignModal } from './CommandCentre'
import { openOrCreateCourtReport } from './CourtReports'
import { AuthImage, CaseGallery } from '../components/Gallery'
import { PresenceBar, TeamPanel, usePresence } from '../components/Team'

const STATUSES = ['Intake', 'Queued', 'Pending Reprocessing', 'In Examination', 'Completed', 'Released']

function WorkLogForm({ c, onSaved }) {
  const { user } = useAuth()
  const forensic = user.perms.includes('forensics.write')
  const { data: equipment } = useApi(() => (forensic ? api.get('/api/quality/equipment') : Promise.resolve([])), [forensic])
  const [f, setF] = useState({ entry_type: user.role === 'DEFR' ? 'field_update' : 'work_update', hours: '2.5', notes: '', exhibit_id: '', equipment_id: '' })
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const types = [['work_update', 'Daily work update'], ['field_update', 'Field update'], ...(forensic ? [['acquisition', 'Digital acquisition'], ['exam_note', 'Examination note']] : [])]
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    try {
      const r = await api.post(`/api/cases/${c.id}/worklogs`, { ...f, hours: Number(f.hours), exhibit_id: f.exhibit_id || null, equipment_id: f.equipment_id || null })
      toast(`Logged · ${r.badge_number} · ${utc(r.created_at)}`)
      setF({ ...f, notes: '', equipment_id: '' }); onSaved()
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  const locked = ['Peer Review', 'Completed', 'Released'].includes(c.status)
  if (locked) return <div className="flex items-center gap-2 rounded-lg bg-violet-50 p-3 text-sm text-violet-800"><Lock className="h-4 w-4" />Case is {c.status} — examination records are locked.</div>
  return (
    <form onSubmit={submit} className="space-y-3">
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Entry type"><select className="input" value={f.entry_type} onChange={(e) => setF({ ...f, entry_type: e.target.value })}>{types.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        <Field label="Hours spent"><input className="input" type="number" step="0.25" min="0" max="24" value={f.hours} onChange={(e) => setF({ ...f, hours: e.target.value })} /></Field>
        <Field label="Exhibit (optional)">
          <select className="input" value={f.exhibit_id} onChange={(e) => setF({ ...f, exhibit_id: e.target.value })}>
            <option value="">—</option>{c.exhibits.map((x) => <option key={x.id} value={x.id}>{x.exhibit_number} · {x.category}</option>)}
          </select>
        </Field>
      </div>
      {f.entry_type === 'acquisition' && (
        <Field label="Write-blocker / acquisition tool (ISO 17025 Clauses 6.4/6.5)" hint="Tools with expired calibration are listed so you can verify the system blocks them.">
          <select className="input" value={f.equipment_id} onChange={(e) => setF({ ...f, equipment_id: e.target.value })}>
            <option value="">Select equipment…</option>
            {(equipment || []).map((q) => <option key={q.id} value={q.id}>{q.asset_tag} · {q.name} · {q.usable ? `calibrated until ${q.calibration_due}` : `⚠ CALIBRATION EXPIRED ${q.calibration_due}`}</option>)}
          </select>
        </Field>
      )}
      <Field label="Notes"><textarea className="input" rows={3} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} placeholder="What did you do today? Findings, blockers, next steps…" /></Field>
      <div className="flex items-center justify-between">
        <span className="text-xs text-slate-400">Auto-stamped with badge <b className="font-mono">{user.badge_number}</b> and server UTC time.</span>
        <Button type="submit" loading={busy} disabled={f.notes.trim().length < 3}><Clock className="h-4 w-4" />Save work log</Button>
      </div>
    </form>
  )
}

function SubmitReviewModal({ open, onClose, c, onDone }) {
  const { data: users } = useApi(() => api.get('/api/users'), [])
  const [t, setT] = useState(''); const [a, setA] = useState(''); const [summary, setSummary] = useState('')
  const [err, setErr] = useState(null); const [busy, setBusy] = useState(false)
  const pool = (users || []).filter((u) => ['REVIEWER', 'DES', 'LAB_MANAGER'].includes(u.role))
  const submit = async () => {
    setBusy(true); setErr(null)
    try { await api.post(`/api/cases/${c.id}/submit-review`, { technical_reviewer_id: t, administrative_reviewer_id: a, summary }); toast('Submitted for peer review'); onDone(); onClose() } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={`Submit ${c.case_number} for two-stage peer review`}>
      <ErrorBanner error={err} />
      <div className="space-y-3">
        <Field label="Technical reviewer"><select className="input" value={t} onChange={(e) => setT(e.target.value)}><option value="">Select…</option>{pool.map((u) => <option key={u.id} value={u.id}>{u.badge_number} · {u.full_name} · {u.role}</option>)}</select></Field>
        <Field label="Administrative reviewer"><select className="input" value={a} onChange={(e) => setA(e.target.value)}><option value="">Select…</option>{pool.map((u) => <option key={u.id} value={u.id}>{u.badge_number} · {u.full_name} · {u.role}</option>)}</select></Field>
        <Field label="Report summary"><textarea className="input" rows={3} value={summary} onChange={(e) => setSummary(e.target.value)} /></Field>
        <p className="text-xs text-slate-500">Submitting locks examination records. Reviewers who worked on this case are rejected by the database (impartiality).</p>
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy} disabled={!t || !a}><Send className="h-4 w-4" />Submit</Button></div>
      </div>
    </Modal>
  )
}

function AssignReviewerModal({ open, onClose, c, onDone }) {
  const { data: users } = useApi(() => api.get('/api/users'), [])
  const [stage, setStage] = useState('technical'); const [rid, setRid] = useState('')
  const [err, setErr] = useState(null); const [busy, setBusy] = useState(false)
  const submit = async () => {
    setBusy(true); setErr(null)
    try { await api.post(`/api/cases/${c.id}/reviewers`, { stage, reviewer_id: rid }); toast('Reviewer assigned'); onDone(); onClose() } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={`Assign peer reviewer — ${c.case_number}`}>
      <ErrorBanner error={err} />
      <div className="space-y-3">
        <Field label="Stage"><select className="input" value={stage} onChange={(e) => setStage(e.target.value)}><option value="technical">Technical</option><option value="administrative">Administrative</option></select></Field>
        <Field label="Reviewer"><select className="input" value={rid} onChange={(e) => setRid(e.target.value)}><option value="">Select…</option>{(users || []).filter((u) => ['REVIEWER', 'DES', 'LAB_MANAGER'].includes(u.role)).map((u) => <option key={u.id} value={u.id}>{u.badge_number} · {u.full_name} · {u.role}</option>)}</select></Field>
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy} disabled={!rid}>Assign</Button></div>
      </div>
    </Modal>
  )
}

function AddOfficerModal({ open, onClose, c, onDone }) {
  const { data: users } = useApi(() => api.get('/api/users'), [])
  const [uid, setUid] = useState(''); const [reason, setReason] = useState('')
  const [err, setErr] = useState(null); const [busy, setBusy] = useState(false)
  const submit = async () => {
    setBusy(true); setErr(null)
    try { await api.post(`/api/cases/${c.id}/assign`, { user_id: uid, assignment: 'support', reason }); toast('Supporting officer assigned'); onDone(); onClose() } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={`Add supporting officer — ${c.case_number}`}>
      <ErrorBanner error={err} />
      <div className="space-y-3">
        <Field label="Officer"><select className="input" value={uid} onChange={(e) => setUid(e.target.value)}><option value="">Select…</option>
          {(users || []).filter((u) => ['DES', 'DEFR'].includes(u.role)).map((u) => {
            const v = u.certifications.some((x) => x.discipline === c.discipline && x.valid)
            return <option key={u.id} value={u.id}>{u.badge_number} · {u.full_name} · {u.role}{u.role === 'DES' ? (v ? ' ✓' : ` ⚠ no valid ${c.discipline} cert`) : ''}</option>
          })}</select></Field>
        <Field label="Reason"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy} disabled={!uid || reason.trim().length < 3}>Assign</Button></div>
      </div>
    </Modal>
  )
}

export default function CaseDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const { data: c, error, loading, reload } = useApi(() => api.get(`/api/cases/${id}`), [id])
  const canLogs = user.perms.includes('worklog.read')
  const { data: logs, reload: reloadLogs } = useApi(() => (canLogs ? api.get(`/api/cases/${id}/worklogs`) : Promise.resolve(null)), [id, canLogs])
  const [modal, setModal] = useState(null)
  const [statusErr, setStatusErr] = useState(null)
  const [newStatus, setNewStatus] = useState('')
  const [ent, setEnt] = useState({ entity_type: 'suspect', value: '' })
  const [endFor, setEndFor] = useState(null)
  const present = usePresence(id, canLogs)

  if (loading && !c) return <Spinner />
  if (error) return <ErrorBanner error={error} />
  const refresh = () => { reload(); reloadLogs() }
  const isAssigned = c.assignments.some((a) => !a.ended_at && String(a.user_id) === String(user.id))
  const canStatus = user.perms.includes('cases.status')
  const canLog = user.perms.includes('worklog.create') && (isAssigned || user.role === 'LAB_MANAGER')
  const canImages = ['worklog.create', 'forensics.write', 'exhibits.write'].some((p) => user.perms.includes(p))

  const changeStatus = async () => {
    setStatusErr(null)
    try { await api.post(`/api/cases/${c.id}/status`, { status: newStatus }); toast(`Status → ${newStatus}`); setNewStatus(''); refresh() } catch (x) { setStatusErr(x) }
  }

  return (
    <div>
      <button onClick={() => navigate(-1)} className="mb-2 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" />Back</button>
      <PageHeader title={<span className="flex flex-wrap items-center gap-2"><span className="font-mono">{c.case_number}</span><StatusBadge status={c.status} />{c.open_ncw > 0 && <Badge tone="rose"><ShieldAlert className="h-3 w-3" />{c.open_ncw} open NCW</Badge>}</span>}
        subtitle={`${c.title} · ${c.discipline} forensics · ${c.priority} · ${c.requesting_agency}`}
        actions={<>
          <Button variant="secondary" onClick={() => navigate(`/reports?case=${c.id}`)}><FileText className="h-4 w-4" />Generate report</Button>
          {user.perms.includes('court.draft') && (isAssigned || user.role === 'LAB_MANAGER') && (
            <Button variant="dark" onClick={() => openOrCreateCourtReport(c.id, navigate).catch((x) => setStatusErr(x))}><Scale className="h-4 w-4" />Court report</Button>
          )}
          {user.perms.includes('review.submit') && c.status === 'In Examination' && (isAssigned || user.role === 'LAB_MANAGER') && <Button onClick={() => setModal('submit')}><Send className="h-4 w-4" />Submit for peer review</Button>}
          {user.perms.includes('review.assign') && <Button variant="secondary" onClick={() => setModal('reviewer')}>Assign reviewer</Button>}
        </>} />

      <PresenceBar present={present} />

      {canStatus && (
        <Card className="mb-5" title="Case status (Lab Manager)">
          <ErrorBanner error={statusErr} onClose={() => setStatusErr(null)} />
          <div className="flex flex-wrap items-end gap-2">
            <Field label="Move case to" className="min-w-[220px]"><select className="input" value={newStatus} onChange={(e) => setNewStatus(e.target.value)}><option value="">Select status…</option>{STATUSES.filter((s) => s !== c.status).map((s) => <option key={s}>{s}</option>)}</select></Field>
            <Button variant="dark" onClick={changeStatus} disabled={!newStatus}>Update status</Button>
            <span className="text-xs text-slate-500">Closure (Completed/Released) is blocked while NCW records are open; Completed also requires both review stages approved.</span>
          </div>
        </Card>
      )}

      <div className="grid gap-5 xl:grid-cols-3">
        <div className="space-y-5 xl:col-span-2">
          {canLogs && <Card title="Case team — who is doing what"><TeamPanel c={c} /></Card>}
          {canLog && <Card title="Log work (Officer Workspace)"><WorkLogForm c={c} onSaved={refresh} /></Card>}
          <Card title="Images & extraction screenshots">
            <CaseGallery caseId={c.id} canAdd={canImages} />
          </Card>
          {canLogs ? (
            <Card title={`Officer work-log trail (${logs?.length ?? 0})`}>
              {!logs?.length ? <Empty>No work logged yet.</Empty> : (
                <ol className="relative space-y-4 border-l border-slate-200 pl-5">
                  {logs.map((w) => (
                    <li key={w.id}>
                      <span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border-2 border-white bg-sky-500" />
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <Badge tone={w.entry_type === 'acquisition' ? 'violet' : w.entry_type === 'exam_note' ? 'sky' : 'slate'}>{titleCase(w.entry_type)}</Badge>
                        <span className="font-medium text-slate-700">{w.full_name}</span>
                        <span className="font-mono text-slate-500">{w.badge_number}</span>
                        <span className="text-slate-400">{utc(w.created_at)}</span>
                        <span className="text-slate-400">· {Number(w.hours)} h</span>
                        {w.exhibit_number && <span className="font-mono text-slate-400">· {w.exhibit_number}</span>}
                        {w.equipment_tag && <Badge>{w.equipment_tag}</Badge>}
                      </div>
                      <p className="mt-1 text-sm text-slate-700">{w.notes}</p>
                    </li>
                  ))}
                </ol>
              )}
            </Card>
          ) : (
            <Card title="Forensic findings"><div className="flex items-center gap-2 text-sm text-slate-500"><Lock className="h-4 w-4" />Work logs and examination findings are restricted for your role ({user.role_label}).</div></Card>
          )}
        </div>

        <div className="space-y-5">
          <Card title="Officers" actions={user.perms.includes('cases.assign') && <>
            <Button size="sm" variant="secondary" onClick={() => setModal('reassign')}><UserCog className="h-3.5 w-3.5" />Reassign lead</Button>
            <Button size="sm" variant="secondary" onClick={() => setModal('add')}><UserPlus className="h-3.5 w-3.5" />Add</Button></>}>
            <ul className="space-y-2">
              {c.assignments.filter((a) => !a.ended_at).map((a) => (
                <li key={a.id} className="flex items-center justify-between text-sm">
                  <div><span className="font-medium">{a.full_name}</span> <span className="font-mono text-xs text-slate-500">{a.badge_number}</span></div>
                  <div className="flex items-center gap-1">
                    <Badge tone={a.assignment === 'lead' ? 'sky' : 'slate'}>{a.assignment === 'lead' ? 'Lead' : 'Supporting'}</Badge>
                    {a.assignment === 'support' && user.perms.includes('cases.assign') && <button title="End assignment" onClick={() => setEndFor(a)} className="text-slate-400 hover:text-rose-600"><UserMinus className="h-4 w-4" /></button>}
                  </div>
                </li>
              ))}
              {!c.assignments.some((a) => !a.ended_at) && <li className="text-sm text-slate-400">No officers assigned.</li>}
            </ul>
            <details className="mt-3 text-xs">
              <summary className="flex cursor-pointer items-center gap-1 text-slate-500"><History className="h-3.5 w-3.5" />Assignment history ({c.assignments.length})</summary>
              <ul className="mt-2 space-y-2">
                {c.assignments.map((a) => (
                  <li key={a.id} className={`rounded border-l-2 pl-2 ${a.ended_at ? 'border-slate-300 text-slate-400' : 'border-sky-500 text-slate-600'}`}>
                    <b>{a.full_name}</b> ({a.badge_number}) as {a.assignment} — {utc(a.assigned_at)} by {a.assigned_by_name}<br />Reason: {a.reason || '—'}
                    {a.ended_at && <><br />Ended {utc(a.ended_at)} by {a.ended_by_name}: {a.end_reason}</>}
                  </li>
                ))}
              </ul>
            </details>
          </Card>

          <Card title="Exhibits">
            {c.exhibits.length === 0 ? <div className="text-sm text-slate-400">No exhibits registered.</div> : (
              <ul className="divide-y divide-slate-100">
                {c.exhibits.map((x) => (
                  <li key={x.id} className="flex items-center gap-3 py-2 text-sm">
                    <Link to={`/custody/${x.id}`} className="shrink-0">
                      {x.has_photo ? <AuthImage src={`/api/exhibits/${x.id}/photo`} alt={x.exhibit_number} className="h-12 w-16 rounded border border-slate-200 object-cover" />
                        : <div className="flex h-12 w-16 items-center justify-center rounded border border-dashed border-slate-200 text-[10px] text-slate-400">no photo</div>}
                    </Link>
                    <div className="min-w-0 flex-1">
                      <Link to={`/custody/${x.id}`} className="font-mono text-xs text-sky-700 hover:underline">{x.exhibit_number}</Link>
                      <div className="truncate text-slate-500">{x.make} {x.model}</div>
                    </div>
                    <div className="flex flex-col items-end gap-1">{!x.seal_intact && <Badge tone="rose">seal broken</Badge>}<Badge>{titleCase(x.status)}</Badge></div>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card title="Linked entities">
            <ul className="space-y-1.5">
              {c.entities.map((e) => (
                <li key={e.id} className="flex items-center gap-2 text-sm">
                  <Badge tone="violet">{titleCase(e.entity_type)}</Badge><span className="break-all font-mono text-xs">{e.value}</span>
                  {user.perms.includes('entities.write') && <button className="ml-auto text-slate-300 hover:text-rose-600" onClick={async () => { await api.del(`/api/cases/${c.id}/entities/${e.id}`); reload() }}><Trash2 className="h-3.5 w-3.5" /></button>}
                </li>
              ))}
              {c.entities.length === 0 && <li className="text-sm text-slate-400">None linked.</li>}
            </ul>
            {user.perms.includes('entities.write') && (
              <div className="mt-3 flex gap-1.5">
                <select className="input w-32" value={ent.entity_type} onChange={(e) => setEnt({ ...ent, entity_type: e.target.value })}>{ENTITY_TYPES.map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</select>
                <input className="input" placeholder="Value" value={ent.value} onChange={(e) => setEnt({ ...ent, value: e.target.value })} />
                <Button size="sm" variant="secondary" disabled={!ent.value.trim()} onClick={async () => { await api.post(`/api/cases/${c.id}/entities`, ent); setEnt({ ...ent, value: '' }); reload() }}><Plus className="h-4 w-4" /></Button>
              </div>
            )}
          </Card>

          {c.reviews && (
            <Card title="Peer review & quality">
              {c.reviews.length === 0 ? <div className="text-sm text-slate-400">No reviews yet.</div> : (
                <ul className="space-y-1.5 text-sm">
                  {c.reviews.map((r) => (
                    <li key={r.id} className="flex items-center justify-between"><span>{titleCase(r.stage)} · {r.reviewer_name}</span>
                      <Badge tone={r.decision === 'approved' ? 'emerald' : r.decision === 'rejected' ? 'rose' : 'amber'}>{r.decision}</Badge></li>
                  ))}
                </ul>
              )}
              {c.ncw?.length > 0 && (
                <ul className="mt-3 space-y-1 border-t border-slate-100 pt-3 text-sm">
                  {c.ncw.map((n) => <li key={n.id} className="flex justify-between"><span>NCW: {n.title}</span><Badge tone={n.status === 'open' ? 'rose' : 'emerald'}>{n.status}</Badge></li>)}
                </ul>
              )}
            </Card>
          )}
          <div className="text-xs text-slate-400">Created {utc(c.created_at)} · last activity {ago(c.last_log_at)}</div>
        </div>
      </div>

      <ReassignModal open={modal === 'reassign'} onClose={() => setModal(null)} caseRow={c} onDone={refresh} />
      {modal === 'submit' && <SubmitReviewModal open onClose={() => setModal(null)} c={c} onDone={refresh} />}
      {modal === 'reviewer' && <AssignReviewerModal open onClose={() => setModal(null)} c={c} onDone={refresh} />}
      {modal === 'add' && <AddOfficerModal open onClose={() => setModal(null)} c={c} onDone={refresh} />}
      <EndAssignmentModal a={endFor} c={c} onClose={() => setEndFor(null)} onDone={refresh} />
    </div>
  )
}

function EndAssignmentModal({ a, c, onClose, onDone }) {
  const [reason, setReason] = useState('')
  const [err, setErr] = useState(null)
  if (!a) return null
  return (
    <Modal open onClose={onClose} title={`End assignment — ${a.full_name}`}>
      <ErrorBanner error={err} />
      <Field label="Reason (kept in assignment history)"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button variant="danger" disabled={reason.trim().length < 3} onClick={async () => {
          try { await api.post(`/api/cases/${c.id}/assignments/${a.id}/end`, { reason }); toast('Assignment ended'); onDone(); onClose() } catch (x) { setErr(x) }
        }}>End assignment</Button>
      </div>
    </Modal>
  )
}
