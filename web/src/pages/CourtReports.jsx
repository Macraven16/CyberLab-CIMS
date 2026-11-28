import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { QRCodeSVG } from 'qrcode.react'
import { Scale, Plus, FileDown, Save, Send, CheckCircle2, XCircle, Stamp, GitBranch, Ban, ShieldCheck, Circle, Lock, KeyRound, ArrowLeft, Undo2, ExternalLink, ChevronDown } from 'lucide-react'
import { api, qs } from '../lib/api'
import { utc, titleCase } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Card, Empty, ErrorBanner, Field, Modal, PageHeader, Spinner, Tabs, toast, useApi } from '../components/ui'

export const STATUS_TONE = { draft: 'slate', in_review: 'amber', approved: 'violet', issued: 'emerald', superseded: 'sky', withdrawn: 'rose' }
const STATUS_LABEL = { draft: 'Draft', in_review: 'In technical review', approved: 'Approved — awaiting issue', issued: 'Issued', superseded: 'Superseded', withdrawn: 'Withdrawn' }
export const CourtStatus = ({ status }) => <Badge tone={STATUS_TONE[status]}>{STATUS_LABEL[status] || status}</Badge>

/** Opens the case's in-progress court report, or creates a new draft. Used from the case page. */
export async function openOrCreateCourtReport(caseId, navigate) {
  const list = await api.get(`/api/court-reports${qs({ case_id: caseId })}`)
  const open = list.find((r) => ['draft', 'in_review', 'approved'].includes(r.status))
  if (open) return navigate(`/court/${open.id}`)
  const r = await api.post('/api/court-reports', { case_id: caseId })
  toast(`Draft ${r.report_number} created`)
  navigate(`/court/${r.id}`)
}

// =================================================================== register
function NewReportModal({ open, onClose }) {
  const nav = useNavigate()
  const { user } = useAuth()
  const { data: cases } = useApi(() => api.get(`/api/cases${qs({ mine: user.role !== 'LAB_MANAGER' })}`), [user.role])
  const [caseId, setCaseId] = useState('')
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  return (
    <Modal open={open} onClose={onClose} title="New court report">
      <ErrorBanner error={err} />
      <Field label="Case" hint="System facts (exhibits, custody integrity, tools & calibration, hashes, your qualifications) are filled in automatically.">
        <select className="input" value={caseId} onChange={(e) => setCaseId(e.target.value)}>
          <option value="">Select a case…</option>
          {(cases || []).map((c) => <option key={c.id} value={c.id}>{c.case_number} · {c.title} ({c.status})</option>)}
        </select>
      </Field>
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button loading={busy} disabled={!caseId} onClick={async () => { setBusy(true); setErr(null); try { await openOrCreateCourtReport(caseId, nav) } catch (x) { setErr(x) } finally { setBusy(false) } }}>Create draft</Button>
      </div>
    </Modal>
  )
}

export function CourtRegister() {
  const { user } = useAuth()
  const can = (p) => user.perms.includes(p)
  const [tab, setTab] = useState(can('court.review') && !can('court.draft') ? 'review' : can('court.authorize') ? 'issue' : 'mine')
  const [newOpen, setNewOpen] = useState(false)
  const { data, error } = useApi(() => api.get('/api/court-reports'), [])
  const rows = useMemo(() => {
    const d = data || []
    if (tab === 'mine') return d.filter((r) => String(r.author_id) === String(user.id))
    if (tab === 'review') return d.filter((r) => r.status === 'in_review' && String(r.reviewer_id) === String(user.id))
    if (tab === 'issue') return d.filter((r) => r.status === 'approved')
    if (tab === 'issued') return d.filter((r) => ['issued', 'superseded', 'withdrawn'].includes(r.status))
    return d
  }, [data, tab, user.id])
  const count = (f) => (data || []).filter(f).length
  const tabs = [
    ...(can('court.draft') ? [['mine', `My reports (${count((r) => String(r.author_id) === String(user.id))})`]] : []),
    ...(can('court.review') ? [['review', `Awaiting my review (${count((r) => r.status === 'in_review' && String(r.reviewer_id) === String(user.id))})`]] : []),
    ...(can('court.authorize') ? [['issue', `Awaiting issue (${count((r) => r.status === 'approved')})`]] : []),
    ['issued', 'Issued register'], ['all', 'All'],
  ]
  return (
    <div>
      <PageHeader title="Court Reports" subtitle="Controlled expert reports for court: drafted by the examiner, independently reviewed, authorised by the Lab Manager, then frozen with a registered SHA-256 and a public verification QR code."
        actions={<>
          <a href="/verify" target="_blank" rel="noreferrer"><Button variant="secondary"><ShieldCheck className="h-4 w-4" />Public verification page</Button></a>
          {can('court.draft') && <Button onClick={() => setNewOpen(true)}><Plus className="h-4 w-4" />New court report</Button>}
        </>} />
      <Card bodyClass="p-0">
        <div className="px-4 pt-3"><Tabs tabs={tabs} value={tab} onChange={setTab} /></div>
        {error ? <div className="p-4"><ErrorBanner error={error} /></div> : !data ? <Spinner /> : !rows.length ? <div className="p-4"><Empty>No reports here.</Empty></div> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100">
              <thead className="bg-slate-50"><tr><th className="th">Report</th><th className="th">Case</th><th className="th">Examiner</th><th className="th">Reviewer</th><th className="th">Status</th><th className="th">Issued (UTC)</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="td whitespace-nowrap"><Link to={`/court/${r.id}`} className="font-mono text-xs font-medium text-sky-700 hover:underline">{r.report_number}</Link><span className="ml-1.5 text-xs text-slate-400">v{r.version}</span><div className="max-w-xs truncate text-xs text-slate-500">{r.title}</div></td>
                    <td className="td font-mono text-xs">{r.case_number}</td>
                    <td className="td whitespace-nowrap text-sm">{r.author_name}<div className="font-mono text-xs text-slate-400">{r.author_badge}</div></td>
                    <td className="td whitespace-nowrap text-sm">{r.reviewer_name || <span className="text-slate-400">—</span>}</td>
                    <td className="td"><CourtStatus status={r.status} /></td>
                    <td className="td whitespace-nowrap text-xs">{r.issued_at ? utc(r.issued_at) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {newOpen && <NewReportModal open onClose={() => setNewOpen(false)} />}
    </div>
  )
}

// =================================================================== workspace
const STEPS = [['draft', 'Draft'], ['in_review', 'Technical review'], ['approved', 'Approved'], ['issued', 'Issued']]

function Stepper({ status }) {
  const idx = status === 'superseded' || status === 'withdrawn' ? 4 : STEPS.findIndex(([k]) => k === status)
  return (
    <ol className="flex flex-wrap items-center gap-2 text-xs">
      {STEPS.map(([k, label], i) => (
        <li key={k} className="flex items-center gap-2">
          <span className={`flex items-center gap-1 rounded-full px-2.5 py-1 font-medium ${i < idx ? 'bg-emerald-100 text-emerald-800' : i === idx ? 'bg-navy-900 text-white' : 'bg-slate-100 text-slate-400'}`}>
            {i < idx ? <CheckCircle2 className="h-3.5 w-3.5" /> : <Circle className="h-3.5 w-3.5" />}{label}
          </span>
          {i < STEPS.length - 1 && <span className="h-px w-4 bg-slate-300" />}
        </li>
      ))}
    </ol>
  )
}

function PinField({ value, onChange, label = 'Your signing PIN' }) {
  return (
    <Field label={<span className="flex items-center gap-1"><KeyRound className="h-3.5 w-3.5" />{label}</span>} hint="Re-entering your PIN applies your electronic signature; it is recorded in the append-only signature trail.">
      <input className="input w-40 font-mono" type="password" inputMode="numeric" value={value} onChange={(e) => onChange(e.target.value)} autoComplete="off" />
    </Field>
  )
}

function ActionModal({ kind, r, onClose, onDone }) {
  const { data: users } = useApi(() => (kind === 'submit' ? api.get('/api/users') : Promise.resolve([])), [kind])
  const [pin, setPin] = useState('')
  const [reviewer, setReviewer] = useState('')
  const [confirm, setConfirm] = useState(false)
  const [comments, setComments] = useState('')
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const nav = useNavigate()
  const go = async (fn, msg) => { setBusy(true); setErr(null); try { const res = await fn(); toast(msg(res)); onDone(res); onClose() } catch (x) { setErr(x) } finally { setBusy(false) } }
  const titles = { submit: 'Sign & submit for technical review', approve: 'Approve report (technical review)', return: 'Return report to examiner', issue: 'Authorise & issue report', mreturn: 'Return to examiner (Lab Manager)', amend: 'Amend issued report', withdraw: 'Withdraw report' }
  return (
    <Modal open onClose={onClose} title={`${titles[kind]} — ${r.report_number} v${r.version}`}>
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <div className="space-y-4">
        {kind === 'submit' && (<>
          <Field label="Independent technical reviewer" hint="Must not have worked on this case — the database rejects anyone who did.">
            <select className="input" value={reviewer} onChange={(e) => setReviewer(e.target.value)}>
              <option value="">Select reviewer…</option>
              {(users || []).filter((u) => ['REVIEWER', 'DES', 'LAB_MANAGER'].includes(u.role) && String(u.id) !== String(r.author_id)).map((u) => <option key={u.id} value={u.id}>{u.badge_number} · {u.full_name} · {u.role}</option>)}
            </select>
          </Field>
          <label className="flex gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
            <input type="checkbox" className="mt-0.5" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />
            <span>I confirm the declaration in section “Declaration”: the facts are true to the best of my knowledge, the opinions are my own, and my duty is to the court.</span>
          </label>
          <PinField value={pin} onChange={setPin} />
          <div className="flex justify-end"><Button loading={busy} disabled={!reviewer || !confirm || pin.length < 4} onClick={() => go(() => api.post(`/api/court-reports/${r.id}/submit`, { reviewer_id: reviewer, pin, confirm_declaration: confirm }), () => 'Signed and submitted for technical review')}><Send className="h-4 w-4" />Sign & submit</Button></div>
        </>)}
        {(kind === 'approve' || kind === 'return') && (<>
          <Field label={kind === 'approve' ? 'Review conclusion' : 'What must the examiner address?'}><textarea className="input" rows={4} value={comments} onChange={(e) => setComments(e.target.value)} placeholder={kind === 'approve' ? 'e.g. Methods appropriate; findings reproduced from the images; opinion supported.' : 'e.g. Finding 3 needs the artefact path and timestamp source.'} /></Field>
          <PinField value={pin} onChange={setPin} />
          <div className="flex justify-end"><Button variant={kind === 'approve' ? 'success' : 'danger'} loading={busy} disabled={comments.trim().length < 3 || pin.length < 4}
            onClick={() => go(() => api.post(`/api/court-reports/${r.id}/review`, { decision: kind === 'approve' ? 'approve' : 'return', comments, pin }), () => (kind === 'approve' ? 'Report approved' : 'Returned to examiner'))}>
            {kind === 'approve' ? <><CheckCircle2 className="h-4 w-4" />Approve & sign</> : <><XCircle className="h-4 w-4" />Return to examiner</>}</Button></div>
        </>)}
        {kind === 'issue' && (<>
          <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">Issuing freezes the report: the system facts are snapshotted, the final PDF is generated and stored, and its SHA-256 is registered for public verification. The report can no longer be edited — corrections require an amended version.</div>
          <PinField value={pin} onChange={setPin} />
          <div className="flex justify-end"><Button variant="dark" loading={busy} disabled={pin.length < 4} onClick={() => go(() => api.post(`/api/court-reports/${r.id}/issue`, { pin }), (res) => `Issued — SHA-256 ${res.sha256.slice(0, 12)}… registered`)}><Stamp className="h-4 w-4" />Authorise & issue</Button></div>
        </>)}
        {kind === 'mreturn' && (<>
          <Field label="Reason"><textarea className="input" rows={3} value={comments} onChange={(e) => setComments(e.target.value)} /></Field>
          <PinField value={pin} onChange={setPin} />
          <div className="flex justify-end"><Button variant="danger" loading={busy} disabled={comments.trim().length < 5 || pin.length < 4} onClick={() => go(() => api.post(`/api/court-reports/${r.id}/return`, { pin, reason: comments }), () => 'Returned to draft')}><Undo2 className="h-4 w-4" />Return</Button></div>
        </>)}
        {kind === 'amend' && (<>
          <div className="rounded-lg bg-sky-50 p-3 text-sm text-sky-900">Creates version {r.version + 1} as a new draft. Version {r.version} stays on record and becomes “superseded” once the amendment is issued; it will still verify, flagged as superseded.</div>
          <Field label="Reason for amendment (printed on the new version)"><textarea className="input" rows={3} value={comments} onChange={(e) => setComments(e.target.value)} placeholder="e.g. Corrected the timestamp in finding 2 following review of the server logs." /></Field>
          <div className="flex justify-end"><Button loading={busy} disabled={comments.trim().length < 10} onClick={() => go(() => api.post(`/api/court-reports/${r.id}/amend`, { reason: comments }), (res) => { nav(`/court/${res.id}`); return `Version ${res.version} draft created` })}><GitBranch className="h-4 w-4" />Create amendment</Button></div>
        </>)}
        {kind === 'withdraw' && (<>
          <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-900">A withdrawn report remains on record and will verify as WITHDRAWN. This cannot be undone.</div>
          <Field label="Reason for withdrawal"><textarea className="input" rows={3} value={comments} onChange={(e) => setComments(e.target.value)} /></Field>
          <PinField value={pin} onChange={setPin} />
          <div className="flex justify-end"><Button variant="danger" loading={busy} disabled={comments.trim().length < 10 || pin.length < 4} onClick={() => go(() => api.post(`/api/court-reports/${r.id}/withdraw`, { pin, reason: comments }), () => 'Report withdrawn')}><Ban className="h-4 w-4" />Withdraw</Button></div>
        </>)}
      </div>
    </Modal>
  )
}

function Facts({ f }) {
  return (
    <details className="group rounded-xl border border-slate-200 bg-white shadow-sm">
      <summary className="flex cursor-pointer items-center justify-between px-4 py-3 text-sm font-semibold text-slate-800">
        System-generated sections (filled automatically{f.generated_at ? `, as of ${utc(f.generated_at)}` : ''})
        <ChevronDown className="h-4 w-4 text-slate-400 transition group-open:rotate-180" />
      </summary>
      <div className="space-y-4 border-t border-slate-100 p-4 text-sm">
        <div><div className="label">Examiner qualifications</div>{f.author.certifications.map((c) => <div key={c.name}>{c.discipline} · {c.name} <Badge tone={c.valid ? 'emerald' : 'rose'}>{c.valid ? `valid to ${c.expires_on}` : 'EXPIRED'}</Badge></div>)}</div>
        <div><div className="label">Items examined & custody integrity</div>
          {f.exhibits.map((e) => <div key={e.id} className="flex flex-wrap items-center gap-2"><span className="font-mono text-xs">{e.exhibit_number}</span><span>{e.make} {e.model}</span><Badge tone={e.seal_intact ? 'slate' : 'rose'}>seal {e.seal_intact ? 'intact' : 'broken'}</Badge><Badge tone={e.chain_ok ? 'emerald' : 'rose'}>{e.custody_rows} custody rows {e.chain_ok ? 'verified' : 'FAILED'}</Badge></div>)}</div>
        <div><div className="label">Acquisitions, tools & calibration</div>{f.acquisitions.length ? f.acquisitions.map((q, i) => <div key={i}>{utc(q.created_at)} · {q.badge_number} · {q.exhibit_number || '—'} · {q.asset_tag} {q.tool} (calibrated until {q.calibration_due})</div>) : <span className="text-slate-400">None recorded</span>}</div>
        <div><div className="label">Annex A — file hashes</div>{f.files.length ? f.files.map((x) => <div key={x.sha256} className="text-xs"><b>{x.filename}</b> <span className="hash">{x.sha256}</span></div>) : <span className="text-slate-400">None</span>}</div>
        {f.request && <div><div className="label">Legal authority (from agency request {f.request.request_number})</div>{f.request.legal_authority}</div>}
      </div>
    </details>
  )
}

export function CourtWorkspace() {
  const { id } = useParams()
  const { user } = useAuth()
  const nav = useNavigate()
  const { data: r, error, loading, reload } = useApi(() => api.get(`/api/court-reports/${id}`), [id])
  const [draft, setDraft] = useState(null)
  const [dirty, setDirty] = useState(false)
  const [modal, setModal] = useState(null)
  const [saveErr, setSaveErr] = useState(null)
  const [saving, setSaving] = useState(false)
  if (loading && !r) return <Spinner />
  if (error) return <ErrorBanner error={error} />
  const content = draft && draft.__id === r.id ? draft : { ...(r.content || {}), __id: r.id }
  const editable = r.can.edit
  const set = (k, v) => { setDraft({ ...content, [k]: v }); setDirty(true) }
  const save = async () => {
    setSaving(true); setSaveErr(null)
    try { const { __id, ...c } = content; await api.put(`/api/court-reports/${r.id}/content`, { content: c }); setDirty(false); toast('Draft saved'); await reload() } catch (x) { setSaveErr(x) } finally { setSaving(false) }
  }
  const act = async (kind) => { if (dirty && editable) await save(); setModal(kind) }
  const blocking = r.readiness.filter((c) => !c.ok)
  const issuedLike = ['issued', 'superseded', 'withdrawn'].includes(r.status)

  return (
    <div>
      <button onClick={() => nav('/court')} className="mb-2 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" />Court reports</button>
      <PageHeader
        title={<span className="flex flex-wrap items-center gap-2"><Scale className="h-5 w-5 text-navy-800" /><span className="font-mono">{r.report_number}</span><span className="text-base font-normal text-slate-400">v{r.version}</span><CourtStatus status={r.status} /></span>}
        subtitle={<>{r.title} · case <Link className="font-mono text-sky-700 hover:underline" to={`/cases/${r.case_id}`}>{r.case_number}</Link> · examiner {r.author_name} ({r.author_badge})</>}
        actions={<Button variant="secondary" onClick={() => api.download(`/api/court-reports/${r.id}/pdf`, `${r.report_number}.pdf`)}><FileDown className="h-4 w-4" />{issuedLike ? 'Download issued PDF' : 'Preview draft PDF'}</Button>} />
      <div className="mb-5"><Stepper status={r.status} /></div>
      {r.amendment_reason && <div className="mb-4 rounded-lg border border-sky-200 bg-sky-50 p-3 text-sm text-sky-900"><b>Amendment of version {r.version - 1}:</b> {r.amendment_reason}</div>}
      {r.status === 'withdrawn' && <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-900"><b>Withdrawn:</b> {r.withdrawn_reason}</div>}
      {r.status === 'draft' && r.review_comments && <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"><b>Returned by reviewer:</b> {r.review_comments}</div>}

      <div className="grid gap-5 xl:grid-cols-3">
        <div className="space-y-5 xl:col-span-2">
          <Card title={editable ? 'Examiner sections (editable while in draft)' : <span className="flex items-center gap-1.5"><Lock className="h-4 w-4" />Examiner sections (locked)</span>}
            actions={editable && <Button size="sm" loading={saving} disabled={!dirty} onClick={save}><Save className="h-4 w-4" />{dirty ? 'Save draft' : 'Saved'}</Button>}>
            <ErrorBanner error={saveErr} onClose={() => setSaveErr(null)} />
            <div className="space-y-4">
              {r.sections.map((s) => (
                <div key={s.key}>
                  <div className="flex items-baseline justify-between"><span className="text-sm font-semibold text-slate-800">{s.label}</span><span className="text-xs text-slate-400">{s.hint}</span></div>
                  {editable
                    ? <textarea className="input mt-1 font-[inherit] leading-relaxed" rows={s.key === 'findings' || s.key === 'declaration' ? 8 : 4} value={content[s.key] || ''} onChange={(e) => set(s.key, e.target.value)} />
                    : <div className="mt-1 whitespace-pre-wrap rounded-md bg-slate-50 p-3 text-sm text-slate-700">{content[s.key] || <span className="italic text-slate-400">[Not completed]</span>}</div>}
                </div>
              ))}
            </div>
          </Card>
          <Facts f={r.facts} />
        </div>

        <div className="space-y-5">
          <Card title="Actions">
            <div className="flex flex-col gap-2">
              {r.can.submit && <Button onClick={() => act('submit')} disabled={blocking.some((c) => c.key === 'content')}><Send className="h-4 w-4" />Sign & submit for review</Button>}
              {r.can.review && <><Button variant="success" onClick={() => setModal('approve')}><CheckCircle2 className="h-4 w-4" />Approve (technical review)</Button><Button variant="danger" onClick={() => setModal('return')}><XCircle className="h-4 w-4" />Return to examiner</Button></>}
              {r.can.issue && <><Button variant="dark" onClick={() => setModal('issue')}><Stamp className="h-4 w-4" />Authorise & issue</Button><Button variant="secondary" onClick={() => setModal('mreturn')}><Undo2 className="h-4 w-4" />Return to examiner</Button></>}
              {r.can.amend && <Button variant="secondary" onClick={() => setModal('amend')}><GitBranch className="h-4 w-4" />Amend (new version)</Button>}
              {r.can.withdraw && <Button variant="ghost" onClick={() => setModal('withdraw')}><Ban className="h-4 w-4" />Withdraw</Button>}
              {!Object.values(r.can).some(Boolean) && <p className="text-sm text-slate-500">{r.status === 'in_review' ? `Waiting for ${r.reviewer_name} to review.` : r.status === 'approved' ? 'Waiting for the Lab Manager to authorise and issue.' : 'No actions available to your role at this stage.'}</p>}
            </div>
          </Card>

          {r.readiness.length > 0 && (
            <Card title="Readiness for court (gates)">
              <ul className="space-y-2 text-sm">
                {r.readiness.map((c) => (
                  <li key={c.key} className="flex gap-2">{c.ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />}
                    <span className={c.ok ? 'text-slate-600' : 'font-medium text-rose-800'}>{c.label}{c.detail && <span className="block text-xs font-normal">{c.detail}</span>}</span></li>
                ))}
              </ul>
            </Card>
          )}

          {issuedLike && r.pdf_sha256 && (
            <Card title="Authenticity">
              <div className="flex gap-3">
                <div className="rounded-lg border border-slate-200 bg-white p-1.5"><QRCodeSVG value={r.verify_url} size={92} /></div>
                <div className="min-w-0 text-xs text-slate-600">
                  <div className="label">Registered SHA-256</div>
                  <div className="hash">{r.pdf_sha256}</div>
                  <a href={r.verify_url.replace(/^https?:\/\/[^/]+/, '')} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 font-medium text-sky-700 hover:underline">Open verification page <ExternalLink className="h-3 w-3" /></a>
                </div>
              </div>
            </Card>
          )}

          <Card title="Signature & audit trail">
            <ol className="space-y-2.5 text-sm">
              {r.events.map((e) => (
                <li key={e.id} className="border-l-2 border-slate-200 pl-3">
                  <div className="flex flex-wrap items-center gap-1.5"><Badge tone={['submitted', 'approved', 'issued'].includes(e.action) ? 'emerald' : ['returned', 'withdrawn'].includes(e.action) ? 'rose' : 'slate'}>{titleCase(e.action)}</Badge>
                    {e.pin_verified && <span className="inline-flex items-center gap-0.5 text-xs text-emerald-700"><KeyRound className="h-3 w-3" />PIN-signed</span>}</div>
                  <div className="text-xs text-slate-500">{e.full_name} ({e.badge_number}) · {utc(e.at)}</div>
                  {e.comment && <div className="text-xs text-slate-600">{e.comment}</div>}
                </li>
              ))}
            </ol>
          </Card>

          {r.versions.length > 1 && (
            <Card title="Versions">
              <ul className="space-y-1.5 text-sm">{r.versions.map((v) => <li key={v.id} className="flex items-center justify-between"><Link to={`/court/${v.id}`} className={`font-mono text-xs ${v.id === r.id ? 'font-bold' : 'text-sky-700 hover:underline'}`}>v{v.version}</Link><CourtStatus status={v.status} /></li>)}</ul>
            </Card>
          )}
        </div>
      </div>
      {modal && <ActionModal kind={modal} r={r} onClose={() => setModal(null)} onDone={() => { setDraft(null); reload() }} />}
    </div>
  )
}
