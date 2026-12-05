import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowRightLeft, CheckCircle2, Circle, CircleDot, Eye, HelpCircle, ListTodo, MessageSquare, OctagonAlert, Plus, Send, UserPlus, Users } from 'lucide-react'
import { api } from '../lib/api'
import { ago, utc } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Empty, ErrorBanner, Field, Modal, Spinner, toast, useApi } from './ui'

const STATUS = {
  todo: { label: 'To do', tone: 'slate', icon: Circle },
  in_progress: { label: 'In progress', tone: 'sky', icon: CircleDot },
  blocked: { label: 'Blocked', tone: 'rose', icon: OctagonAlert },
  done: { label: 'Done', tone: 'emerald', icon: CheckCircle2 },
}
const KIND = { note: { label: 'Note', tone: 'slate', icon: MessageSquare }, handover: { label: 'Handover', tone: 'amber', icon: ArrowRightLeft }, question: { label: 'Question', tone: 'violet', icon: HelpCircle } }

const initials = (n) => (n || '?').split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase()
const COLORS = ['bg-navy-700', 'bg-gold-500', 'bg-emerald-600', 'bg-violet-600', 'bg-sky-600', 'bg-rose-600']
const colorFor = (id) => COLORS[[...String(id)].reduce((a, c) => a + c.charCodeAt(0), 0) % COLORS.length]

export function Avatar({ id, name, size = 'h-8 w-8 text-xs', ring }) {
  return <span title={name} className={`inline-flex shrink-0 items-center justify-center rounded-full font-semibold text-white ${size} ${colorFor(id)} ${ring ? 'ring-2 ring-emerald-400 ring-offset-2' : ''}`}>{initials(name)}</span>
}

/** Heartbeat so teammates can see who else has the case open right now. */
export function usePresence(caseId, enabled) {
  const [present, setPresent] = useState([])
  useEffect(() => {
    if (!enabled) return undefined
    let live = true
    const beat = () => api.post(`/api/cases/${caseId}/presence`).then((r) => live && setPresent(r.present)).catch(() => {})
    beat()
    const t = setInterval(() => { if (document.visibilityState === 'visible') beat() }, 10000)
    return () => { live = false; clearInterval(t) }
  }, [caseId, enabled])
  return present
}

export function PresenceBar({ present }) {
  if (!present.length) return null
  return (
    <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
      <Eye className="h-4 w-4" />
      <div className="flex -space-x-2">{present.map((p) => <Avatar key={p.user_id} id={p.user_id} name={p.full_name} size="h-6 w-6 text-[10px]" ring />)}</div>
      <span><b>{present.map((p) => p.full_name).join(', ')}</b> {present.length === 1 ? 'is' : 'are'} also working on this case right now.</span>
    </div>
  )
}

function AddMemberModal({ open, onClose, caseId, discipline, members, onDone }) {
  const { data: users } = useApi(() => api.get('/api/users'), [])
  const [uid, setUid] = useState(''); const [reason, setReason] = useState('Co-examiner to share the workload')
  const [err, setErr] = useState(null); const [busy, setBusy] = useState(false)
  const onTeam = new Set(members.map((m) => String(m.user_id)))
  const pool = (users || []).filter((u) => ['DES', 'DEFR'].includes(u.role) && !onTeam.has(String(u.id)))
  const submit = async () => {
    setBusy(true); setErr(null)
    try { await api.post(`/api/cases/${caseId}/team`, { user_id: uid, reason }); toast('Officer added to the case team'); onDone(); onClose() } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title="Add a co-examiner to this case">
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <div className="space-y-3">
        <Field label="Officer" hint={`Examiners need a valid ${discipline} certification (ISO 17025 Clause 6.2) — the database checks this.`}>
          <select className="input" value={uid} onChange={(e) => setUid(e.target.value)}><option value="">Select…</option>
            {pool.map((u) => {
              const ok = u.role !== 'DES' || u.certifications.some((c) => c.discipline === discipline && c.valid)
              return <option key={u.id} value={u.id}>{u.badge_number} · {u.full_name} · {u.role}{u.role === 'DES' ? (ok ? ' ✓' : ` ⚠ no valid ${discipline} cert`) : ''}</option>
            })}</select>
        </Field>
        <Field label="Reason (kept in assignment history)"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy} disabled={!uid || reason.trim().length < 3}><UserPlus className="h-4 w-4" />Add to team</Button></div>
      </div>
    </Modal>
  )
}

function TaskRow({ t, me, canManage, members, onChange }) {
  const [err, setErr] = useState(null)
  const S = STATUS[t.status]
  const mine = String(t.assigned_to) === String(me)
  const patch = async (b) => { setErr(null); try { await api.patch(`/api/tasks/${t.id}`, b); onChange() } catch (x) { setErr(x) } }
  return (
    <li className={`rounded-lg border p-2.5 ${mine ? 'border-gold-400 bg-gold-300/10' : 'border-slate-200 bg-white'}`}>
      <div className="flex flex-wrap items-center gap-2">
        <S.icon className={`h-4 w-4 ${t.status === 'done' ? 'text-emerald-600' : t.status === 'blocked' ? 'text-rose-600' : t.status === 'in_progress' ? 'text-sky-600' : 'text-slate-400'}`} />
        <span className={`text-sm font-medium ${t.status === 'done' ? 'text-slate-400 line-through' : 'text-slate-800'}`}>{t.title}</span>
        {t.exhibit_number && <Badge>{t.exhibit_number.split('-').slice(-1)[0]} · {t.make} {t.model}</Badge>}
        <span className="ml-auto flex items-center gap-1.5 text-xs text-slate-500"><Avatar id={t.assigned_to} name={t.assigned_name} size="h-5 w-5 text-[9px]" />{t.assigned_name}{mine && <Badge tone="amber">you</Badge>}</span>
      </div>
      {t.note && <div className="mt-1 pl-6 text-xs text-slate-500">“{t.note}”</div>}
      {(mine || canManage) && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5 pl-6">
          {Object.entries(STATUS).map(([k, v]) => (
            <button key={k} disabled={t.status === k} onClick={() => patch({ status: k })}
              className={`rounded-full px-2 py-0.5 text-[11px] ring-1 ${t.status === k ? 'bg-navy-900 text-white ring-navy-900' : 'text-slate-600 ring-slate-300 hover:bg-slate-50'}`}>{v.label}</button>
          ))}
          {canManage && (
            <select className="ml-auto rounded border border-slate-300 px-1.5 py-0.5 text-[11px]" value={t.assigned_to} onChange={(e) => patch({ assigned_to: e.target.value })} title="Reassign task">
              {members.map((m) => <option key={m.user_id} value={m.user_id}>→ {m.full_name}</option>)}
            </select>
          )}
        </div>
      )}
      {err && <div className="mt-2"><ErrorBanner error={err} onClose={() => setErr(null)} /></div>}
    </li>
  )
}

function TaskBoard({ caseId, data, me, exhibits, onChange }) {
  const [f, setF] = useState({ title: '', assigned_to: '', exhibit_id: '' })
  const [err, setErr] = useState(null); const [busy, setBusy] = useState(false)
  const add = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    try { await api.post(`/api/cases/${caseId}/tasks`, { ...f, exhibit_id: f.exhibit_id || null }); toast('Task assigned'); setF({ ...f, title: '' }); onChange() } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  const open = data.tasks.filter((t) => t.status !== 'done')
  const done = data.tasks.filter((t) => t.status === 'done')
  return (
    <div>
      {data.can.manage && (
        <form onSubmit={add} className="mb-3 grid gap-2 rounded-lg bg-slate-50 p-2.5 sm:grid-cols-[1fr_1fr_auto] 2xl:grid-cols-[2fr_1fr_1fr_auto]">
          <input className="input sm:col-span-3 2xl:col-span-1" placeholder="Task, e.g. Extract and parse WhatsApp on E01" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
          <select className="input" value={f.exhibit_id} onChange={(e) => setF({ ...f, exhibit_id: e.target.value })}><option value="">Whole case</option>{exhibits.map((x) => <option key={x.id} value={x.id}>{x.exhibit_number.split('-').slice(-1)[0]} · {x.make} {x.model}</option>)}</select>
          <select className="input" value={f.assigned_to} onChange={(e) => setF({ ...f, assigned_to: e.target.value })}><option value="">Assign to…</option>{data.members.map((m) => <option key={m.user_id} value={m.user_id}>{m.full_name}</option>)}</select>
          <Button type="submit" loading={busy} disabled={f.title.trim().length < 3 || !f.assigned_to}><Plus className="h-4 w-4" />Assign</Button>
        </form>
      )}
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      {data.tasks.length === 0 ? <Empty>No tasks yet.{data.can.manage ? ' Split the work between the team above — one task per exhibit or line of enquiry.' : ' The lead officer divides the work here.'}</Empty> : (
        <>
          <ul className="space-y-2">{open.map((t) => <TaskRow key={t.id} t={t} me={me} canManage={data.can.manage} members={data.members} onChange={onChange} />)}</ul>
          {done.length > 0 && (
            <details className="mt-3"><summary className="cursor-pointer text-xs text-slate-500">{done.length} completed task{done.length > 1 ? 's' : ''}</summary>
              <ul className="mt-2 space-y-2">{done.map((t) => <TaskRow key={t.id} t={t} me={me} canManage={data.can.manage} members={data.members} onChange={onChange} />)}</ul>
            </details>
          )}
        </>
      )}
    </div>
  )
}

function renderBody(text) {
  return text.split(/(@[A-Za-z]{3}-\d{3})/g).map((part, i) => (/^@[A-Za-z]{3}-\d{3}$/.test(part)
    ? <span key={i} className="whitespace-nowrap rounded bg-gold-300/40 px-1 font-mono text-[12px] text-navy-900">{part}</span> : <span key={i}>{part}</span>))
}

function Thread({ caseId, data, me, exhibits, onChange }) {
  const [body, setBody] = useState(''); const [kind, setKind] = useState('note'); const [exhibitId, setExhibitId] = useState('')
  const [err, setErr] = useState(null); const [busy, setBusy] = useState(false)
  const end = useRef(null)
  const count = data.messages.length
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }) }, [count])
  const send = async (e) => {
    e?.preventDefault(); setBusy(true); setErr(null)
    try { await api.post(`/api/cases/${caseId}/messages`, { body, kind, exhibit_id: exhibitId || null }); setBody(''); setKind('note'); setExhibitId(''); onChange() } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  const others = data.members.filter((m) => String(m.user_id) !== String(me))
  return (
    <div>
      <div className="max-h-96 space-y-3 overflow-y-auto pr-1">
        {count === 0 && <Empty>No messages yet. Use the thread for handovers and questions between the officers on this case — it is kept with the case record.</Empty>}
        {data.messages.map((m) => {
          const K = KIND[m.kind]
          const mine = String(m.user_id) === String(me)
          return (
            <div key={m.id} className={`flex gap-2.5 ${mine ? 'flex-row-reverse' : ''}`}>
              <Avatar id={m.user_id} name={m.full_name} />
              <div className={`max-w-[85%] rounded-xl px-3 py-2 text-sm ${m.mentions_me ? 'bg-gold-300/25 ring-1 ring-gold-400' : mine ? 'bg-navy-900 text-white' : 'bg-slate-100 text-slate-800'}`}>
                <div className={`mb-0.5 flex flex-wrap items-center gap-1.5 text-[11px] ${mine ? 'text-slate-300' : 'text-slate-500'}`}>
                  <b>{m.full_name}</b><span className="font-mono">{m.badge_number}</span>
                  {m.kind !== 'note' && <Badge tone={K.tone}><K.icon className="h-3 w-3" />{K.label}</Badge>}
                  {m.exhibit_number && <span className="font-mono">· {m.exhibit_number.split('-').slice(-1)[0]}</span>}
                  <span title={utc(m.created_at)}>· {ago(m.created_at)}</span>
                </div>
                <div className="whitespace-pre-wrap">{renderBody(m.body)}</div>
              </div>
            </div>
          )
        })}
        <div ref={end} />
      </div>
      {data.can.post && (
        <form onSubmit={send} className="mt-3 space-y-2 border-t border-slate-100 pt-3">
          <ErrorBanner error={err} onClose={() => setErr(null)} />
          <div className="flex flex-wrap gap-1.5">
            {Object.entries(KIND).map(([k, v]) => (
              <button type="button" key={k} onClick={() => setKind(k)} className={`flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs ring-1 ${kind === k ? 'bg-navy-900 text-white ring-navy-900' : 'text-slate-600 ring-slate-300'}`}><v.icon className="h-3 w-3" />{v.label}</button>
            ))}
            <select className="ml-auto rounded border border-slate-300 px-1.5 text-xs" value={exhibitId} onChange={(e) => setExhibitId(e.target.value)}><option value="">About: whole case</option>{exhibits.map((x) => <option key={x.id} value={x.id}>About {x.exhibit_number.split('-').slice(-1)[0]}</option>)}</select>
          </div>
          <textarea className="input" rows={2} value={body} onChange={(e) => setBody(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && body.trim().length >= 2) send() }}
            placeholder={kind === 'handover' ? 'What you did, where you stopped, what the next officer should do…' : 'Message the case team — type @ and a badge to mention, e.g. @DES-302'} />
          <div className="flex flex-wrap items-center gap-1.5">
            {others.map((m) => <button type="button" key={m.user_id} onClick={() => setBody((b) => `${b}${b && !b.endsWith(' ') ? ' ' : ''}@${m.badge_number} `)} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600 hover:bg-gold-300/40">@{m.badge_number}</button>)}
            <span className="text-[11px] text-slate-400">Kept permanently with the case record · ⌘/Ctrl+Enter to send</span>
            <Button type="submit" size="sm" className="ml-auto" loading={busy} disabled={body.trim().length < 2}><Send className="h-3.5 w-3.5" />Send</Button>
          </div>
        </form>
      )}
    </div>
  )
}

/** Everything two (or more) officers need to work one case together. */
export function TeamPanel({ c }) {
  const { user } = useAuth()
  const { data, error, loading, reload } = useApi(() => api.get(`/api/cases/${c.id}/team`), [c.id])
  const [tab, setTab] = useState('tasks')
  const [adding, setAdding] = useState(false)
  const myOpen = useMemo(() => (data?.tasks || []).filter((t) => t.status !== 'done' && String(t.assigned_to) === String(user.id)).length, [data, user.id])
  if (error) return <ErrorBanner error={error} />
  if (loading && !data) return <Spinner />
  const d = { ...data, myBadge: user.badge_number }
  const unreadMentions = data.messages.filter((m) => m.mentions_me).length
  return (
    <div>
      <div className="mb-4 grid gap-2 sm:grid-cols-2">
        {data.members.map((m) => (
          <div key={m.user_id} className="flex items-center gap-3 rounded-lg border border-slate-200 p-2.5">
            <Avatar id={m.user_id} name={m.full_name} ring={data.present.some((p) => p.user_id === String(m.user_id))} />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5 text-sm"><b className="truncate">{m.full_name}</b>{String(m.user_id) === String(user.id) && <Badge tone="amber">you</Badge>}</div>
              <div className="text-[11px] text-slate-500"><span className="font-mono">{m.badge_number}</span> · {m.assignment === 'lead' ? 'Lead officer' : 'Co-examiner'}{m.role === 'DES' && !m.certified && <span className="text-rose-600"> · cert lapsed</span>}</div>
              <div className="text-[11px] text-slate-400">{Number(m.hours)} h logged · {m.open_tasks} open / {m.done_tasks} done{m.last_log_at && ` · last log ${ago(m.last_log_at)}`}</div>
            </div>
          </div>
        ))}
        {data.can.add_member && (
          <button onClick={() => setAdding(true)} className="flex items-center justify-center gap-2 rounded-lg border-2 border-dashed border-slate-200 p-2.5 text-sm text-slate-500 hover:border-gold-400 hover:text-navy-900"><UserPlus className="h-4 w-4" />Add co-examiner</button>
        )}
      </div>
      <div className="mb-3 flex gap-1 border-b border-slate-200">
        {[['tasks', `Work split (${data.tasks.filter((t) => t.status !== 'done').length} open${myOpen ? ` · ${myOpen} yours` : ''})`, ListTodo], ['thread', `Team thread (${data.messages.length})${unreadMentions ? ` · ${unreadMentions} @you` : ''}`, MessageSquare]].map(([k, l, I]) => (
          <button key={k} onClick={() => setTab(k)} className={`-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm ${tab === k ? 'border-gold-400 font-medium text-navy-900' : 'border-transparent text-slate-500 hover:text-slate-800'}`}><I className="h-4 w-4" />{l}</button>
        ))}
      </div>
      {tab === 'tasks' ? <TaskBoard caseId={c.id} data={d} me={user.id} exhibits={c.exhibits} onChange={reload} />
        : <Thread caseId={c.id} data={d} me={user.id} exhibits={c.exhibits} onChange={reload} />}
      {adding && <AddMemberModal open onClose={() => setAdding(false)} caseId={c.id} discipline={c.discipline} members={data.members} onDone={reload} />}
    </div>
  )
}

export { Users as TeamIcon }
