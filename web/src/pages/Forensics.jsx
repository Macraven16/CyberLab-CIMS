import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Upload, Download, Lock, FileCheck2 } from 'lucide-react'
import { api, qs } from '../lib/api'
import { bytes, utc, titleCase } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Card, Empty, ErrorBanner, Field, PageHeader, Spinner, Tabs, toast, useApi } from '../components/ui'

function UploadForm({ onDone }) {
  const { data: cases } = useApi(() => api.get('/api/cases'), [])
  const [caseId, setCaseId] = useState('')
  const { data: exhibits } = useApi(() => (caseId ? api.get(`/api/exhibits${qs({ case_id: caseId })}`) : Promise.resolve([])), [caseId])
  const [exhibitId, setExhibitId] = useState('')
  const [notes, setNotes] = useState('')
  const [file, setFile] = useState(null)
  const [result, setResult] = useState(null)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null); setResult(null)
    try {
      const fd = new FormData()
      fd.append('case_id', caseId); if (exhibitId) fd.append('exhibit_id', exhibitId); fd.append('notes', notes); fd.append('file', file)
      const r = await api.upload('/api/forensics/files', fd)
      setResult(r); toast('File stored and hashed server-side'); onDone()
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <form onSubmit={submit} className="space-y-3">
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Case"><select className="input" value={caseId} onChange={(e) => { setCaseId(e.target.value); setExhibitId('') }}><option value="">Select…</option>{(cases || []).filter((c) => !['Peer Review', 'Completed', 'Released'].includes(c.status)).map((c) => <option key={c.id} value={c.id}>{c.case_number} · {c.title}</option>)}</select></Field>
        <Field label="Source exhibit (optional)"><select className="input" value={exhibitId} onChange={(e) => setExhibitId(e.target.value)} disabled={!caseId}><option value="">—</option>{(exhibits || []).map((x) => <option key={x.id} value={x.id}>{x.exhibit_number} · {x.make} {x.model}</option>)}</select></Field>
      </div>
      <Field label="Sample file (.txt, .zip, .dd … ≤ 100 MB in local mode)"><input type="file" className="text-sm" onChange={(e) => setFile(e.target.files?.[0] || null)} /></Field>
      <Field label="Notes"><input className="input" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="e.g. Logical extraction export, tool version…" /></Field>
      <div className="flex justify-end"><Button type="submit" loading={busy} disabled={!caseId || !file}><Upload className="h-4 w-4" />Upload & hash</Button></div>
      {result && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm">
          <div className="flex items-center gap-2 font-medium text-emerald-800"><FileCheck2 className="h-4 w-4" />{result.filename} · {bytes(result.size_bytes)} · {result.storage_backend}</div>
          <div className="hash mt-1">SHA-256 {result.sha256}</div><div className="hash">MD5&nbsp;&nbsp;&nbsp;&nbsp; {result.md5}</div>
          <div className="hash">{result.storage_uri}</div>
        </div>
      )}
    </form>
  )
}

function Reprocessing() {
  const { user } = useAuth()
  const [status, setStatus] = useState('')
  const { data, error, reload } = useApi(() => api.get(`/api/forensics/reprocessing${qs({ status })}`), [status])
  const canWrite = user.perms.includes('forensics.write')
  const statuses = ['encrypted', 'locked', 'queued', 'in_progress', 'unlocked', 'failed']
  const update = async (id, s) => { await api.post(`/api/exhibits/${id}/reprocessing`, { reprocessing_status: s }); toast('Queue updated'); reload() }
  return (
    <Card title="Reprocessing queue — encrypted / locked devices" actions={
      <select className="input w-44" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All statuses</option>{statuses.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</select>} bodyClass="p-0">
      {error ? <div className="p-4"><ErrorBanner error={error} /></div> : !data ? <Spinner /> : !data.length ? <div className="p-4"><Empty>No devices in this state.</Empty></div> : (
        <table className="min-w-full divide-y divide-slate-100">
          <thead className="bg-slate-50"><tr><th className="th">Exhibit</th><th className="th">Device</th><th className="th">Case</th><th className="th">Status</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {data.map((x) => (
              <tr key={x.id}>
                <td className="td font-mono text-xs"><Link to={`/custody/${x.id}`} className="text-sky-700 hover:underline">{x.exhibit_number}</Link></td>
                <td className="td">{x.make} {x.model}<div className="font-mono text-[11px] text-slate-400">{x.serial_imei}</div></td>
                <td className="td"><Link to={`/cases/${x.case_id}`} className="font-mono text-xs text-sky-700 hover:underline">{x.case_number}</Link><div className="text-xs text-slate-400">{x.case_status}</div></td>
                <td className="td">{canWrite ? (
                  <select className="input w-40" value={x.reprocessing_status} onChange={(e) => update(x.id, e.target.value)}>{statuses.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}<option value="none">Remove from queue</option></select>
                ) : <Badge tone="amber"><Lock className="h-3 w-3" />{titleCase(x.reprocessing_status)}</Badge>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  )
}

export default function Forensics() {
  const { user } = useAuth()
  const [params, setParams] = useSearchParams()
  const tab = ['files', 'notes', 'queue'].includes(params.get('tab')) ? params.get('tab') : 'files'
  const setTab = (t) => setParams({ tab: t }, { replace: true })
  const files = useApi(() => api.get('/api/forensics/files'), [])
  const notes = useApi(() => api.get('/api/forensics/notes'), [])
  return (
    <div>
      <PageHeader title="Forensic Modules" subtitle="Evidence files with server-side SHA-256/MD5, examination notes and the reprocessing queue" />
      <Tabs value={tab} onChange={setTab} tabs={[['files', 'Evidence files'], ['notes', 'Examination notes'], ['queue', 'Reprocessing queue']]} />
      {tab === 'files' && (
        <div className="grid gap-5 xl:grid-cols-3">
          {user.perms.includes('forensics.write') && <Card title="Upload sample / image file" className="xl:col-span-1"><UploadForm onDone={files.reload} /></Card>}
          <Card title="Stored evidence files" className={user.perms.includes('forensics.write') ? 'xl:col-span-2' : 'xl:col-span-3'} bodyClass="p-0 overflow-x-auto">
            {files.error ? <div className="p-4"><ErrorBanner error={files.error} /></div> : !files.data ? <Spinner /> : !files.data.length ? <div className="p-4"><Empty>No files yet.</Empty></div> : (
              <table className="min-w-full divide-y divide-slate-100">
                <thead className="bg-slate-50"><tr><th className="th">File</th><th className="th">Case</th><th className="th">Hashes</th><th className="th"></th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {files.data.map((f) => (
                    <tr key={f.id}>
                      <td className="td"><div className="font-medium">{f.filename}</div><div className="text-xs text-slate-400">{bytes(f.size_bytes)} · {f.storage_backend} · {utc(f.uploaded_at)} · {f.uploaded_by_badge}</div></td>
                      <td className="td font-mono text-xs">{f.case_number}{f.exhibit_number && <div className="text-slate-400">{f.exhibit_number}</div>}</td>
                      <td className="td max-w-md"><div className="hash">SHA-256 {f.sha256}</div><div className="hash">MD5 {f.md5}</div></td>
                      <td className="td"><Button size="sm" variant="ghost" onClick={() => api.download(`/api/forensics/files/${f.id}/download`, f.filename)}><Download className="h-4 w-4" /></Button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </div>
      )}
      {tab === 'notes' && (
        <Card title="Examination notes & acquisitions" bodyClass="p-0">
          {notes.error ? <div className="p-4"><ErrorBanner error={notes.error} /></div> : !notes.data ? <Spinner /> : (
            <ul className="divide-y divide-slate-100">
              {notes.data.map((n) => (
                <li key={n.id} className="p-4 text-sm">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <Badge tone={n.entry_type === 'acquisition' ? 'violet' : 'sky'}>{titleCase(n.entry_type)}</Badge>
                    <Link to={`/cases/${n.case_id}`} className="font-mono text-sky-700 hover:underline">{n.case_number}</Link>
                    <span>{n.full_name} <span className="font-mono text-slate-500">{n.badge_number}</span></span>
                    {n.equipment_tag && <Badge>{n.equipment_tag}</Badge>}
                    <span className="ml-auto text-slate-400">{utc(n.created_at)} · {Number(n.hours)} h</span>
                  </div>
                  <p className="mt-1 text-slate-700">{n.notes}</p>
                </li>
              ))}
            </ul>
          )}
          <div className="border-t border-slate-100 p-3 text-xs text-slate-500">To add a note or log an acquisition, open the case from <Link to="/my-cases" className="text-sky-700 underline">My Assigned Cases</Link>.</div>
        </Card>
      )}
      {tab === 'queue' && <Reprocessing />}
    </div>
  )
}
