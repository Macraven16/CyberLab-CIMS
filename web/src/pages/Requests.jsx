import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, ArrowRightCircle, Check, CheckCircle2, Circle, Lock, MessageSquare, Package, Plus, Send, Trash2, XCircle } from 'lucide-react'
import { api } from '../lib/api'
import { ago, date, utc, CATEGORIES, DISCIPLINES, ENTITY_TYPES, GROUP_TONE, titleCase } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Card, Empty, ErrorBanner, Field, Modal, PageHeader, Spinner, StatusBadge, Tabs, toast, useApi } from '../components/ui'

const REQ_TONE = { submitted: 'amber', triaged: 'sky', accepted: 'violet', rejected: 'rose', converted: 'emerald' }
const URG_TONE = { Low: 'slate', Normal: 'slate', High: 'amber', Urgent: 'rose' }
const PROGRESS_TONE = { 'Declared': 'slate', 'Awaiting delivery to lab': 'amber', 'Received — in secure vault': 'sky', 'Under examination': 'violet', 'Released / returned': 'emerald' }

export function RequestStatus({ status }) {
  return <Badge tone={REQ_TONE[status] || 'slate'}>{titleCase(status)}</Badge>
}

const blankItem = { category: 'smartphone', make: '', model: '', serial_imei: '', seal_no: '', description: '' }

function NewRequestModal({ open, onClose }) {
  const { user } = useAuth()
  const nav = useNavigate()
  const [f, setF] = useState({ requesting_agency: '', officer_name: user.full_name, officer_contact: '', offence: '', urgency: 'Normal', discipline: 'mobile', requested_examinations: '', legal_authority: '', summary: '' })
  const [items, setItems] = useState([{ ...blankItem }])
  const [entities, setEntities] = useState([])
  const [ent, setEnt] = useState({ entity_type: 'suspect', value: '' })
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const setItem = (i, k) => (e) => setItems(items.map((it, j) => (j === i ? { ...it, [k]: e.target.value } : it)))
  const ready = f.requesting_agency && f.officer_contact && f.offence.length >= 3 && f.requested_examinations.length >= 5 && f.legal_authority.length >= 3 && items.length > 0

  const submit = async () => {
    setBusy(true); setErr(null)
    try {
      const r = await api.post('/api/requests', { ...f, items, entities })
      toast(`Request ${r.request_number} submitted to the lab`)
      onClose(); nav(`/requests/${r.id}`)
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }

  return (
    <Modal open={open} onClose={onClose} title="New examination request" wide>
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Requesting agency / unit"><input className="input" value={f.requesting_agency} onChange={set('requesting_agency')} placeholder="e.g. CID Financial Crimes" /></Field>
        <Field label="Investigating officer"><input className="input" value={f.officer_name} onChange={set('officer_name')} /></Field>
        <Field label="Officer contact (phone / email)"><input className="input" value={f.officer_contact} onChange={set('officer_contact')} /></Field>
        <Field label="Offence under investigation"><input className="input" value={f.offence} onChange={set('offence')} /></Field>
        <Field label="Urgency"><select className="input" value={f.urgency} onChange={set('urgency')}>{['Low', 'Normal', 'High', 'Urgent'].map((u) => <option key={u}>{u}</option>)}</select></Field>
        <Field label="Type of examination"><select className="input" value={f.discipline} onChange={set('discipline')}>{DISCIPLINES.map((d) => <option key={d} value={d}>{titleCase(d)} forensics</option>)}</select></Field>
        <Field label="Legal authority" hint="Warrant, court order or production order reference" className="sm:col-span-2"><input className="input font-mono" value={f.legal_authority} onChange={set('legal_authority')} placeholder="SW/ACC/2026/0000" /></Field>
        <Field label="Examinations requested" className="sm:col-span-2"><textarea className="input" rows={2} value={f.requested_examinations} onChange={set('requested_examinations')} placeholder="What should the lab look for?" /></Field>
        <Field label="Case summary (optional)" className="sm:col-span-2"><textarea className="input" rows={2} value={f.summary} onChange={set('summary')} /></Field>
      </div>

      <div className="mt-4">
        <div className="label">Items you will deliver to the lab</div>
        <div className="space-y-2">
          {items.map((it, i) => (
            <div key={i} className="grid gap-2 rounded-lg border border-slate-200 p-2 sm:grid-cols-[130px_1fr_1fr_1fr_110px_auto]">
              <select className="input" value={it.category} onChange={setItem(i, 'category')} aria-label="Item category">{CATEGORIES.map((c) => <option key={c} value={c}>{titleCase(c)}</option>)}</select>
              <input className="input" placeholder="Make" value={it.make} onChange={setItem(i, 'make')} />
              <input className="input" placeholder="Model" value={it.model} onChange={setItem(i, 'model')} />
              <input className="input font-mono" placeholder="Serial / IMEI" value={it.serial_imei} onChange={setItem(i, 'serial_imei')} />
              <input className="input font-mono" placeholder="Seal #" value={it.seal_no} onChange={setItem(i, 'seal_no')} />
              <Button variant="ghost" disabled={items.length === 1} onClick={() => setItems(items.filter((_, j) => j !== i))} aria-label="Remove item"><Trash2 className="h-4 w-4" /></Button>
            </div>
          ))}
        </div>
        <Button variant="secondary" size="sm" className="mt-2" onClick={() => setItems([...items, { ...blankItem }])}><Plus className="h-4 w-4" />Add item</Button>
      </div>

      <div className="mt-4">
        <div className="label">Persons &amp; identifiers of interest (optional)</div>
        <div className="grid gap-2 sm:grid-cols-[160px_1fr_auto]">
          <select className="input" value={ent.entity_type} onChange={(e) => setEnt({ ...ent, entity_type: e.target.value })}>{ENTITY_TYPES.map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</select>
          <input className="input" placeholder="Name, phone, wallet, IP…" value={ent.value} onChange={(e) => setEnt({ ...ent, value: e.target.value })} />
          <Button variant="secondary" disabled={!ent.value.trim()} onClick={() => { setEntities([...entities, ent]); setEnt({ ...ent, value: '' }) }}><Plus className="h-4 w-4" />Add</Button>
        </div>
        {entities.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {entities.map((e, i) => <Badge key={i}>{titleCase(e.entity_type)}: {e.value}<button onClick={() => setEntities(entities.filter((_, j) => j !== i))} aria-label="Remove">×</button></Badge>)}
          </div>
        )}
      </div>
      <div className="mt-5 flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy} disabled={!ready}><Send className="h-4 w-4" />Submit request</Button></div>
    </Modal>
  )
}

export function ConvertModal({ request, onClose, onDone }) {
  const nav = useNavigate()
  const { data: users } = useApi(() => api.get('/api/users'), [])
  const [f, setF] = useState({ title: `${request.offence} — ${request.requesting_agency}`, discipline: request.discipline, priority: request.urgency, lead_officer_id: '' })
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const officers = (users || []).filter((u) => ['DES', 'DEFR'].includes(u.role))
  const certOk = (u) => u.role !== 'DES' || u.certifications.some((c) => c.discipline === f.discipline && c.valid)
  const go = async () => {
    setBusy(true); setErr(null)
    try {
      const r = await api.post(`/api/requests/${request.id}/convert`, { ...f, lead_officer_id: f.lead_officer_id || null })
      toast(`${request.request_number} converted to case ${r.case_number}`)
      onDone?.(r); onClose(); nav(`/cases/${r.case_id}`)
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title={`Convert ${request.request_number} to a case`}>
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <p className="mb-3 text-sm text-slate-600">Creates a new <b>CYB</b> case in <i>Intake</i>, copies the agency, offence and declared entities, and links the {request.item_count} declared item(s) so the custodian can receive them as exhibits.</p>
      <div className="grid gap-3">
        <Field label="Case title"><input className="input" value={f.title} onChange={set('title')} /></Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Discipline"><select className="input" value={f.discipline} onChange={set('discipline')}>{DISCIPLINES.map((d) => <option key={d}>{d}</option>)}</select></Field>
          <Field label="Priority"><select className="input" value={f.priority} onChange={set('priority')}>{['Low', 'Normal', 'High', 'Urgent'].map((p) => <option key={p}>{p}</option>)}</select></Field>
        </div>
        <Field label="Lead officer (optional)" hint="Clause 6.2: examiners without a valid certificate for this discipline are blocked">
          <select className="input" value={f.lead_officer_id} onChange={set('lead_officer_id')}>
            <option value="">Assign later</option>
            {officers.map((u) => <option key={u.id} value={u.id}>{u.badge_number} · {u.full_name}{certOk(u) ? '' : ' — no valid cert'}</option>)}
          </select>
        </Field>
      </div>
      <div className="mt-5 flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant="success" onClick={go} loading={busy}><ArrowRightCircle className="h-4 w-4" />Create case</Button></div>
    </Modal>
  )
}

function RequestTable({ rows, lab, onConvert }) {
  if (!rows.length) return <Empty>No requests here.</Empty>
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px]">
        <thead className="border-b border-slate-200 bg-slate-50"><tr>
          <th className="th">Request</th><th className="th">{lab ? 'Agency / officer' : 'Offence'}</th>{lab && <th className="th">Offence</th>}
          <th className="th">Urgency</th><th className="th">Items</th><th className="th">Status</th><th className="th">Case</th>{lab && <th className="th" />}
        </tr></thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r) => (
            <tr key={r.id} className="hover:bg-slate-50">
              <td className="td"><Link to={`/requests/${r.id}`} className="whitespace-nowrap font-mono font-medium text-sky-700 hover:underline">{r.request_number}</Link><div className="text-xs text-slate-400">{ago(r.created_at)}</div></td>
              {lab ? <td className="td"><div>{r.requesting_agency}</div><div className="text-xs text-slate-500">{r.officer_name}</div></td> : <td className="td">{r.offence}</td>}
              {lab && <td className="td">{r.offence}<div className="text-xs text-slate-400">{r.discipline}</div></td>}
              <td className="td"><Badge tone={URG_TONE[r.urgency]}>{r.urgency}</Badge></td>
              <td className="td">{r.case_id ? `${r.received_count}/${r.item_count} received` : r.item_count}</td>
              <td className="td"><RequestStatus status={r.status} /></td>
              <td className="td">{r.case_number ? (
                <div className="whitespace-nowrap"><span className="font-mono text-xs">{r.case_number}</span>{' '}<Badge tone={GROUP_TONE[r.status_group]}>{r.status_group}</Badge></div>
              ) : '—'}</td>
              {lab && <td className="td text-right">{['submitted', 'triaged', 'accepted'].includes(r.status) && onConvert && (
                <Button size="sm" variant="success" onClick={() => onConvert(r)}><ArrowRightCircle className="h-3.5 w-3.5" />Convert to case</Button>
              )}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Requests() {
  const { user } = useAuth()
  const lab = user.perms.includes('requests.read_all')
  const canConvert = user.perms.includes('requests.convert')
  const canSubmit = user.perms.includes('requests.submit')
  const [tab, setTab] = useState('open')
  const [newOpen, setNewOpen] = useState(false)
  const [converting, setConverting] = useState(null)
  const { data, error, loading, reload } = useApi(() => api.get('/api/requests'), [])
  const rows = data || []
  const open = rows.filter((r) => ['submitted', 'triaged', 'accepted'].includes(r.status))
  const views = { open, converted: rows.filter((r) => r.status === 'converted'), rejected: rows.filter((r) => r.status === 'rejected'), all: rows }
  const counts = { submitted: 0, triaged: 0, accepted: 0, ...Object.fromEntries(Object.entries(rows.reduce((a, r) => ({ ...a, [r.status]: (a[r.status] || 0) + 1 }), {}))) }

  return (
    <div>
      <PageHeader
        title={lab ? 'Agency request inbox' : 'My examination requests'}
        subtitle={lab ? 'Examination requests submitted by requesting agencies — triage, accept or reject, and convert to a case.' : 'Submit requests to the Cybercrime Unit lab and track the progress of your exhibits.'}
        actions={canSubmit && <Button onClick={() => setNewOpen(true)}><Plus className="h-4 w-4" />New request</Button>}
      />
      <ErrorBanner error={error} />
      {lab && (
        <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[['New', counts.submitted, 'text-amber-700'], ['In triage', counts.triaged, 'text-sky-700'], ['Accepted', counts.accepted, 'text-violet-700'], ['Converted', counts.converted || 0, 'text-emerald-700']].map(([k, v, t]) => (
            <div key={k} className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm"><div className="text-xs font-semibold uppercase text-slate-500">{k}</div><div className={`text-2xl font-semibold ${t}`}>{v}</div></div>
          ))}
        </div>
      )}
      <Card bodyClass="p-0">
        <div className="px-4 pt-3"><Tabs tabs={[['open', `Open (${open.length})`], ['converted', 'Converted'], ['rejected', 'Rejected'], ['all', 'All']]} value={tab} onChange={setTab} /></div>
        {loading && !data ? <Spinner /> : <RequestTable rows={views[tab]} lab={lab} onConvert={canConvert ? setConverting : null} />}
      </Card>
      {newOpen && <NewRequestModal open onClose={() => { setNewOpen(false); reload() }} />}
      {converting && <ConvertModal request={converting} onClose={() => setConverting(null)} onDone={reload} />}
    </div>
  )
}

const STEPS = [['submitted', 'Submitted'], ['triaged', 'Triaged by lab'], ['accepted', 'Accepted'], ['converted', 'Case opened']]

function Stepper({ status }) {
  const order = STEPS.map((s) => s[0])
  const idx = status === 'rejected' ? -1 : order.indexOf(status)
  if (status === 'rejected') {
    return <div className="flex items-center gap-2 rounded-lg bg-rose-50 p-3 text-sm text-rose-800"><XCircle className="h-5 w-5" />This request was rejected by the lab.</div>
  }
  return (
    <ol className="flex flex-wrap items-center gap-2">
      {STEPS.map(([k, label], i) => (
        <li key={k} className="flex items-center gap-2">
          {i <= idx ? <CheckCircle2 className="h-5 w-5 text-emerald-600" /> : <Circle className="h-5 w-5 text-slate-300" />}
          <span className={`text-sm ${i <= idx ? 'font-medium text-slate-800' : 'text-slate-400'}`}>{label}</span>
          {i < STEPS.length - 1 && <span className="mx-1 h-px w-8 bg-slate-200" />}
        </li>
      ))}
    </ol>
  )
}

export function RequestDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const lab = user.perms.includes('requests.read_all')
  const canTriage = user.perms.includes('requests.triage')
  const canDecide = user.perms.includes('requests.decide')
  const canConvert = user.perms.includes('requests.convert')
  const { data: r, error, loading, reload } = useApi(() => api.get(`/api/requests/${id}`), [id])
  const [comment, setComment] = useState('')
  const [internal, setInternal] = useState(false)
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')
  const [converting, setConverting] = useState(false)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)

  if (loading && !r) return <Spinner />
  if (error) return <ErrorBanner error={error} />
  const openStatus = ['submitted', 'triaged', 'accepted'].includes(r.status)
  const act = async (fn, msg) => {
    setBusy(true); setErr(null)
    try { await fn(); if (msg) toast(msg); await reload() } catch (x) { setErr(x) } finally { setBusy(false) }
  }

  return (
    <div>
      <Link to="/requests" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" />{lab ? 'Request inbox' : 'My requests'}</Link>
      <PageHeader
        title={<span className="flex flex-wrap items-center gap-2"><span className="font-mono">{r.request_number}</span><RequestStatus status={r.status} /><Badge tone={URG_TONE[r.urgency]}>{r.urgency}</Badge></span>}
        subtitle={`${r.offence} · ${r.requesting_agency} · submitted ${utc(r.created_at)}`}
        actions={openStatus && (
          <>
            {canDecide && r.status !== 'accepted' && <Button variant="secondary" onClick={() => act(() => api.post(`/api/requests/${id}/decision`, { decision: 'accept' }), 'Request accepted')} loading={busy}><Check className="h-4 w-4" />Accept</Button>}
            {canDecide && <Button variant="secondary" onClick={() => setRejecting(true)}><XCircle className="h-4 w-4 text-rose-600" />Reject</Button>}
            {canConvert && <Button variant="success" onClick={() => setConverting(true)}><ArrowRightCircle className="h-4 w-4" />Convert to case</Button>}
          </>
        )}
      />
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <Card className="mb-4"><Stepper status={r.status} />
        {r.status === 'rejected' && r.decision_reason && <p className="mt-2 text-sm text-slate-700"><b>Reason:</b> {r.decision_reason}</p>}
        {r.case_number && (
          <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg bg-slate-50 p-3 text-sm">
            <span>Lab case</span>
            {lab ? <Link to={`/cases/${r.case_id}`} className="font-mono font-semibold text-sky-700 hover:underline">{r.case_number}</Link> : <span className="font-mono font-semibold">{r.case_number}</span>}
            <Badge tone={GROUP_TONE[r.status_group]}>{r.status_group}</Badge>
            {lab && r.case_status && <StatusBadge status={r.case_status} />}
            <span className="text-slate-500">· {r.received_count} of {r.item_count} item(s) received</span>
          </div>
        )}
      </Card>

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Card title={<span className="flex items-center gap-2"><Package className="h-4 w-4" />Declared items &amp; exhibit progress</span>} bodyClass="p-0">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px]">
                <thead className="border-b border-slate-200 bg-slate-50"><tr><th className="th">#</th><th className="th">Item</th><th className="th">Serial / seal</th><th className="th">Exhibit</th><th className="th">Progress</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {r.items.map((it) => (
                    <tr key={it.id}>
                      <td className="td">{it.item_no}</td>
                      <td className="td">{titleCase(it.category)}<div className="text-xs text-slate-500">{[it.make, it.model].filter(Boolean).join(' ') || '—'}</div></td>
                      <td className="td"><div className="font-mono text-xs">{it.serial_imei || '—'}</div><div className="font-mono text-xs text-slate-400">{it.seal_no || ''}</div></td>
                      <td className="td">{it.exhibit_number ? <span className="whitespace-nowrap font-mono text-xs">{it.exhibit_number}</span> : '—'}{it.received_at && <div className="whitespace-nowrap text-xs text-slate-400">received {date(it.received_at)}</div>}</td>
                      <td className="td"><Badge tone={PROGRESS_TONE[it.progress] || 'slate'}>{it.progress}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!lab && r.case_id && <p className="border-t border-slate-100 px-4 py-2 text-xs text-slate-400"><Lock className="mr-1 inline h-3 w-3" />Examination findings are released only through the formal lab report.</p>}
          </Card>

          <Card title={<span className="flex items-center gap-2"><MessageSquare className="h-4 w-4" />{lab ? 'Triage thread' : 'Messages with the lab'}</span>}>
            {r.comments.length === 0 ? <Empty>No messages yet.</Empty> : (
              <ul className="space-y-3">
                {r.comments.map((c, i) => (
                  <li key={i} className={`rounded-lg p-3 text-sm ${c.internal ? 'border border-dashed border-amber-300 bg-amber-50' : c.role === 'REQUESTER' ? 'bg-slate-50' : 'bg-sky-50'}`}>
                    <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-slate-500"><b className="text-slate-700">{c.by_name}</b><span className="font-mono">{c.by_badge}</span><span>{utc(c.at)}</span>{c.internal && <Badge tone="amber"><Lock className="h-3 w-3" />Internal — not visible to requester</Badge>}</div>
                    <div className="whitespace-pre-wrap text-slate-800">{c.text}</div>
                  </li>
                ))}
              </ul>
            )}
            {(canTriage || openStatus) && (
              <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); act(() => api.post(`/api/requests/${id}/comments`, { text: comment, internal }), 'Message added').then(() => { setComment(''); setInternal(false) }) }}>
                <textarea className="input" rows={2} value={comment} onChange={(e) => setComment(e.target.value)} placeholder={lab ? 'Triage comment or question for the requesting officer…' : 'Reply to the lab…'} />
                <div className="flex items-center justify-between gap-2">
                  {canTriage ? <label className="flex items-center gap-2 text-xs text-slate-600"><input type="checkbox" checked={internal} onChange={(e) => setInternal(e.target.checked)} />Internal note (lab only)</label> : <span />}
                  <Button type="submit" size="sm" disabled={comment.trim().length < 2} loading={busy}><Send className="h-3.5 w-3.5" />{canTriage && r.status === 'submitted' ? 'Comment & mark triaged' : 'Send'}</Button>
                </div>
              </form>
            )}
          </Card>
        </div>

        <Card title="Request details">
          <dl className="space-y-3 text-sm">
            {[['Requesting agency', r.requesting_agency], ['Investigating officer', r.officer_name], ['Contact', r.officer_contact], ['Offence', r.offence],
              ['Examination type', `${titleCase(r.discipline)} forensics`], ['Legal authority', r.legal_authority], ['Examinations requested', r.requested_examinations], ['Summary', r.summary || '—']].map(([k, v]) => (
              <div key={k}><dt className="label">{k}</dt><dd className="whitespace-pre-wrap text-slate-800">{v}</dd></div>
            ))}
            {r.entities.length > 0 && <div><dt className="label">Persons &amp; identifiers</dt><dd className="flex flex-wrap gap-1.5">{r.entities.map((e, i) => <Badge key={i}>{titleCase(e.entity_type)}: {e.value}</Badge>)}</dd></div>}
            {lab && Object.entries(r.people).map(([k, v]) => <div key={k}><dt className="label">{titleCase(k)}</dt><dd>{v}</dd></div>)}
          </dl>
        </Card>
      </div>

      <Modal open={rejecting} onClose={() => setRejecting(false)} title={`Reject ${r.request_number}`}>
        <Field label="Reason (shared with the requesting officer)"><textarea className="input" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. No legal authority supplied; outside lab scope" /></Field>
        <div className="mt-4 flex justify-end gap-2"><Button variant="secondary" onClick={() => setRejecting(false)}>Cancel</Button>
          <Button variant="danger" disabled={reason.trim().length < 5} loading={busy} onClick={() => act(() => api.post(`/api/requests/${id}/decision`, { decision: 'reject', reason }), 'Request rejected').then(() => setRejecting(false))}>Reject request</Button></div>
      </Modal>
      {converting && <ConvertModal request={r} onClose={() => setConverting(false)} />}
    </div>
  )
}

