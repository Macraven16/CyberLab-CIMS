import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Plus, Search, Trash2, AlertTriangle } from 'lucide-react'
import { api, qs } from '../lib/api'
import { ago, utc, DISCIPLINES, ENTITY_TYPES, titleCase, daysSince } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Card, Empty, ErrorBanner, Field, Modal, PageHeader, Spinner, StatusBadge, toast, useApi } from '../components/ui'

function NewCaseWizard({ open, onClose }) {
  const { user } = useAuth()
  const nav = useNavigate()
  const canAssign = user.perms.includes('cases.assign')
  const { data: officers } = useApi(() => api.get('/api/users'), [])
  const [step, setStep] = useState(1)
  const [f, setF] = useState({ title: '', description: '', discipline: 'computer', priority: 'Normal', requesting_agency: '', offence: '', lead_officer_id: '', support_officer_ids: [] })
  const [entities, setEntities] = useState([])
  const [ent, setEnt] = useState({ entity_type: 'suspect', value: '', notes: '' })
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const officerList = (officers || []).filter((o) => ['DES', 'DEFR'].includes(o.role))

  const submit = async () => {
    setBusy(true); setErr(null)
    try {
      const body = { ...f, lead_officer_id: f.lead_officer_id || null, entities }
      const res = await api.post('/api/cases', body)
      toast(`Case ${res.case_number} created`)
      onClose(); nav(`/cases/${res.id}`)
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }

  return (
    <Modal open={open} onClose={onClose} title={`New case intake — step ${step} of 3`} wide>
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <div className="mb-4 flex gap-2 text-xs">
        {['Case details', 'Entities', 'Officers & confirm'].map((s, i) => (
          <div key={s} className={`flex-1 rounded-full px-3 py-1 text-center font-medium ${step === i + 1 ? 'bg-sky-600 text-white' : step > i + 1 ? 'bg-sky-100 text-sky-800' : 'bg-slate-100 text-slate-500'}`}>{i + 1}. {s}</div>
        ))}
      </div>
      {step === 1 && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Case title" className="sm:col-span-2"><input className="input" value={f.title} onChange={set('title')} placeholder="e.g. Mobile-money fraud — Kumasi" /></Field>
          <Field label="Forensic discipline" hint="Drives ISO 17025 Clause 6.2 competence checks">
            <select className="input" value={f.discipline} onChange={set('discipline')}>{DISCIPLINES.map((d) => <option key={d}>{d}</option>)}</select>
          </Field>
          <Field label="Priority"><select className="input" value={f.priority} onChange={set('priority')}>{['Low', 'Normal', 'High', 'Urgent'].map((p) => <option key={p}>{p}</option>)}</select></Field>
          <Field label="Requesting agency"><input className="input" value={f.requesting_agency} onChange={set('requesting_agency')} /></Field>
          <Field label="Offence"><input className="input" value={f.offence} onChange={set('offence')} /></Field>
          <Field label="Description / examination request" className="sm:col-span-2"><textarea className="input" rows={3} value={f.description} onChange={set('description')} /></Field>
        </div>
      )}
      {step === 2 && (
        <div>
          <div className="grid gap-2 sm:grid-cols-[160px_1fr_1fr_auto]">
            <select className="input" value={ent.entity_type} onChange={(e) => setEnt({ ...ent, entity_type: e.target.value })}>{ENTITY_TYPES.map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</select>
            <input className="input" placeholder="Value (name, IP, wallet…)" value={ent.value} onChange={(e) => setEnt({ ...ent, value: e.target.value })} />
            <input className="input" placeholder="Notes (optional)" value={ent.notes} onChange={(e) => setEnt({ ...ent, notes: e.target.value })} />
            <Button variant="secondary" disabled={!ent.value.trim()} onClick={() => { setEntities([...entities, ent]); setEnt({ ...ent, value: '', notes: '' }) }}><Plus className="h-4 w-4" />Link</Button>
          </div>
          <ul className="mt-3 divide-y divide-slate-100 rounded-lg border border-slate-200">
            {entities.length === 0 && <li className="p-3 text-sm text-slate-400">No linked entities yet (optional).</li>}
            {entities.map((e, i) => (
              <li key={i} className="flex items-center gap-2 px-3 py-2 text-sm">
                <Badge tone="violet">{titleCase(e.entity_type)}</Badge><span className="font-mono">{e.value}</span><span className="text-slate-400">{e.notes}</span>
                <button className="ml-auto text-slate-400 hover:text-rose-600" onClick={() => setEntities(entities.filter((_, j) => j !== i))}><Trash2 className="h-4 w-4" /></button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {step === 3 && (
        <div className="space-y-4">
          {canAssign ? (
            <>
              <Field label="Lead officer" hint="Examiners without a valid certification for this discipline will be blocked by the database (Clause 6.2).">
                <select className="input" value={f.lead_officer_id} onChange={set('lead_officer_id')}>
                  <option value="">Leave unassigned (Queued)</option>
                  {officerList.map((o) => {
                    const v = o.certifications.some((c) => c.discipline === f.discipline && c.valid)
                    return <option key={o.id} value={o.id}>{o.badge_number} · {o.full_name} · {o.role}{o.role === 'DES' ? (v ? ' ✓' : ' ⚠ not certified') : ''}</option>
                  })}
                </select>
              </Field>
              <Field label="Supporting officers">
                <div className="flex flex-wrap gap-2">
                  {officerList.filter((o) => o.id !== f.lead_officer_id).map((o) => (
                    <label key={o.id} className="flex items-center gap-1.5 rounded-md border border-slate-200 px-2 py-1 text-sm">
                      <input type="checkbox" checked={f.support_officer_ids.includes(o.id)}
                        onChange={(e) => setF({ ...f, support_officer_ids: e.target.checked ? [...f.support_officer_ids, o.id] : f.support_officer_ids.filter((x) => x !== o.id) })} />
                      {o.badge_number} {o.full_name}
                    </label>
                  ))}
                </div>
              </Field>
            </>
          ) : (
            <div className="rounded-lg bg-sky-50 p-3 text-sm text-sky-800">You ({user.badge_number}) will be recorded as the lead officer for this intake request. The Lab Manager can reassign it.</div>
          )}
          <div className="rounded-lg bg-slate-50 p-3 text-sm">
            <div><b>{f.title || '(untitled)'}</b> · {f.discipline} · {f.priority}</div>
            <div className="text-slate-500">{f.requesting_agency} {f.offence && `· ${f.offence}`} · {entities.length} linked entities</div>
            <div className="mt-1 text-xs text-slate-400">A sequential case ID (CYB-YYYY-NNNN) is generated by the database on save.</div>
          </div>
        </div>
      )}
      <div className="mt-5 flex justify-between">
        <Button variant="secondary" onClick={() => (step === 1 ? onClose() : setStep(step - 1))}>{step === 1 ? 'Cancel' : 'Back'}</Button>
        {step < 3 ? <Button onClick={() => setStep(step + 1)} disabled={step === 1 && f.title.trim().length < 3}>Next</Button>
          : <Button onClick={submit} loading={busy}>Create case</Button>}
      </div>
    </Modal>
  )
}

export default function Cases({ mine = false }) {
  const { user } = useAuth()
  const [q, setQ] = useState('')
  const [params, setParams] = useSearchParams()
  const group = ['Pending', 'Ongoing', 'Finished'].includes(params.get('group')) ? params.get('group') : ''
  const setGroup = (g) => setParams(g ? { group: g } : {}, { replace: true })
  const [wizard, setWizard] = useState(false)
  const { data, error, loading } = useApi(() => api.get(`/api/cases${qs({ q, group, mine })}`), [q, group, mine])

  return (
    <div>
      <PageHeader title={mine ? 'My Assigned Cases' : 'Case Register'}
        subtitle={mine ? `Officer workspace for ${user.full_name} (${user.badge_number}) — open a case to log daily work` : 'Searchable register of all cases visible to your role'}
        actions={user.perms.includes('cases.create') && <Button onClick={() => setWizard(true)}><Plus className="h-4 w-4" />New case</Button>} />
      <Card bodyClass="p-0">
        <div className="flex flex-wrap gap-2 border-b border-slate-100 p-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
            <input className="input pl-8" placeholder="Search case #, title, agency, entity (IP, wallet, suspect)…" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <div className="flex rounded-md ring-1 ring-slate-300">
            {['', 'Pending', 'Ongoing', 'Finished'].map((g) => (
              <button key={g} onClick={() => setGroup(g)} className={`px-3 py-1.5 text-sm first:rounded-l-md last:rounded-r-md ${group === g ? 'bg-slate-900 text-white' : 'bg-white text-slate-600 hover:bg-slate-50'}`}>{g || 'All'}</button>
            ))}
          </div>
        </div>
        {error ? <div className="p-4"><ErrorBanner error={error} /></div> : loading && !data ? <Spinner /> : data.length === 0 ? <div className="p-4"><Empty>No cases match.</Empty></div> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100">
              <thead className="bg-slate-50"><tr>
                <th className="th">Case #</th><th className="th">Title</th><th className="th">Status</th><th className="th">Lead officer</th><th className="th">Exhibits</th><th className="th">Last work log</th>
              </tr></thead>
              <tbody className="divide-y divide-slate-100">
                {data.map((c) => {
                  const stale = c.status_group === 'Ongoing' && daysSince(c.last_log_at) > 5
                  return (
                    <tr key={c.id} className="hover:bg-slate-50">
                      <td className="td whitespace-nowrap"><Link to={`/cases/${c.id}`} className="font-mono font-medium text-sky-700 hover:underline">{c.case_number}</Link></td>
                      <td className="td">
                        <div className="font-medium text-slate-800">{c.title}</div>
                        <div className="text-xs text-slate-400">{c.discipline} · {c.priority} · {c.requesting_agency}</div>
                      </td>
                      <td className="td"><div className="flex flex-wrap gap-1"><StatusBadge status={c.status} />{c.open_ncw > 0 && <Badge tone="rose">NCW open</Badge>}</div></td>
                      <td className="td whitespace-nowrap">{c.lead_name ? <>{c.lead_name}<div className="font-mono text-xs text-slate-400">{c.lead_badge}</div></> : <span className="text-slate-400">Unassigned</span>}</td>
                      <td className="td tabular-nums">{c.exhibit_count}</td>
                      <td className="td whitespace-nowrap">
                        <span className={stale ? 'font-medium text-amber-700' : ''}>{stale && <AlertTriangle className="mr-1 inline h-3.5 w-3.5" />}{ago(c.last_log_at)}</span>
                        <div className="text-xs text-slate-400">{utc(c.last_log_at)}</div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {wizard && <NewCaseWizard open={wizard} onClose={() => setWizard(false)} />}
    </div>
  )
}
