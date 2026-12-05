import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ShieldCheck, ShieldX, FileDown, ArrowRightLeft, ScanLine, Search, FlaskConical, KeyRound, CheckCircle2, XCircle, Link2 } from 'lucide-react'
import { api, qs } from '../lib/api'
import { utc, titleCase } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Card, Empty, ErrorBanner, Field, Modal, PageHeader, Spinner, toast, useApi } from '../components/ui'
import { AuthImage, CaseGallery } from '../components/Gallery'
import { ScannerModal } from '../components/Labels'

function IntegrityBanner({ verified, rows, broken }) {
  return verified ? (
    <div className="flex items-center gap-3 rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-emerald-900">
      <ShieldCheck className="h-8 w-8 text-emerald-600" />
      <div><div className="text-lg font-semibold">Hash Chain Verified</div><div className="text-sm">All {rows} custody row(s) recompute to their stored SHA-256 and link to the previous row.</div></div>
    </div>
  ) : (
    <div className="flex items-center gap-3 rounded-xl border border-rose-400 bg-rose-50 p-4 text-rose-900">
      <ShieldX className="h-8 w-8 text-rose-600" />
      <div><div className="text-lg font-semibold">Tamper Detected</div><div className="text-sm">Row(s) {broken.join(', ')} fail SHA-256 recomputation or chain linkage. This record must be treated as compromised.</div></div>
    </div>
  )
}

function HandoffModal({ open, onClose, data, onDone }) {
  const { user } = useAuth()
  const ex = data.exhibit
  const { data: users } = useApi(() => api.get('/api/users'), [])
  const [f, setF] = useState({ action: 'transfer', to_user_id: '', releasing_pin: '', receiving_pin: '', location: '', notes: '' })
  const [scanned, setScanned] = useState(null)
  const [scanOpen, setScanOpen] = useState(false)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const receivers = (users || []).filter((u) => ['CUSTODIAN', 'DES', 'DEFR', 'LAB_MANAGER'].includes(u.role) && String(u.id) !== String(ex.current_holder_id))
  const to = receivers.find((u) => String(u.id) === f.to_user_id)
  const submit = async () => {
    setBusy(true); setErr(null)
    try {
      const r = await api.post(`/api/exhibits/${ex.id}/custody`, { ...f, to_user_id: f.action === 'release' ? null : f.to_user_id || null, scanned_code: scanned })
      toast(`Custody row #${r.id} appended · ${r.row_hash.slice(0, 12)}…`)
      onDone(); onClose()
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={`Dual-party custody handoff — ${ex.exhibit_number}`} wide>
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 p-3 text-sm">
        <div>Current holder: <b>{ex.holder_name || '—'}</b> <span className="font-mono text-xs">{ex.holder_badge}</span> · status {titleCase(ex.status)}</div>
        {scanned ? <Badge tone="emerald"><CheckCircle2 className="h-3 w-3" />Scanned {scanned}</Badge>
          : <Button size="sm" variant="secondary" onClick={() => setScanOpen(true)}><ScanLine className="h-4 w-4" />Scan exhibit to confirm</Button>}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Action"><select className="input" value={f.action} onChange={(e) => setF({ ...f, action: e.target.value })}>
          <option value="transfer">Transfer / check out to officer</option>
          <option value="check_in">Return to vault (check in)</option>
          {user.perms.includes('exhibits.write') && <option value="release">Release from lab custody</option>}
        </select></Field>
        {f.action === 'transfer' && <Field label="Receiving party"><select className="input" value={f.to_user_id} onChange={(e) => setF({ ...f, to_user_id: e.target.value })}><option value="">Select…</option>{receivers.map((u) => <option key={u.id} value={u.id}>{u.badge_number} · {u.full_name} · {u.role}</option>)}</select></Field>}
        <div className="rounded-lg border border-slate-200 p-3 sm:col-span-2">
          <div className="label flex items-center gap-1"><KeyRound className="h-3.5 w-3.5" />Dual-party verification (local mode: PIN entry stands in for FIDO2/badge tap)</div>
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label={`Releasing party PIN — ${ex.holder_name || 'holder'}`}><input className="input" type="password" value={f.releasing_pin} onChange={(e) => setF({ ...f, releasing_pin: e.target.value })} /></Field>
            {f.action !== 'release' && <Field label={`Receiving party PIN — ${f.action === 'check_in' ? 'Evidence Custodian' : to?.full_name || 'receiver'}`}><input className="input" type="password" value={f.receiving_pin} onChange={(e) => setF({ ...f, receiving_pin: e.target.value })} /></Field>}
          </div>
        </div>
        <Field label="Location"><input className="input" value={f.location} onChange={(e) => setF({ ...f, location: e.target.value })} placeholder={f.action === 'check_in' ? 'Defaults to assigned vault slot' : 'Examination Lab 1'} /></Field>
        <Field label={f.action === 'release' ? 'Released to (name, agency, authority) *' : 'Notes'}><input className="input" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
      </div>
      <div className="mt-4 flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button onClick={submit} loading={busy} disabled={!f.releasing_pin || (f.action === 'transfer' && (!f.to_user_id || !f.receiving_pin)) || (f.action === 'check_in' && !f.receiving_pin)}><ArrowRightLeft className="h-4 w-4" />Record handoff</Button></div>
      <ScannerModal open={scanOpen} onClose={() => setScanOpen(false)} candidates={[ex.exhibit_number]} title="Scan the exhibit you are handing over"
        onResult={(found, code) => { setScanOpen(false); if (found.id === ex.id) setScanned(code); else setErr({ code: 'SCAN_MISMATCH', message: `Scanned ${code} is a different exhibit` }) }} />
    </Modal>
  )
}

function VerifyAllModal({ open, onClose }) {
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  const run = async () => { setBusy(true); try { setRes(await api.post('/api/custody/verify-all')) } finally { setBusy(false) } }
  return (
    <Modal open={open} onClose={() => { onClose(); setRes(null) }} title="Verify entire chain of custody" wide>
      {!res ? (
        <div className="text-center">
          <p className="text-sm text-slate-600">Recomputes the SHA-256 of every custody row in the database and checks each row's link to its predecessor.</p>
          <Button className="mt-4" onClick={run} loading={busy}><ShieldCheck className="h-4 w-4" />Run full verification</Button>
        </div>
      ) : (
        <div>
          <IntegrityBanner verified={res.verified} rows={res.rows_checked} broken={res.results.filter((r) => !r.verified).map((r) => r.exhibit_number)} />
          <p className="my-3 text-sm text-slate-500">{res.exhibits_checked} exhibits · {res.rows_checked} rows checked at {utc(new Date())}</p>
          <div className="max-h-80 overflow-y-auto rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-100 text-sm">
              <tbody className="divide-y divide-slate-100">
                {res.results.map((r) => (
                  <tr key={r.exhibit_id}><td className="td font-mono text-xs">{r.exhibit_number}</td><td className="td">{r.rows} rows</td>
                    <td className="td">{r.verified ? <Badge tone="emerald">verified</Badge> : <Badge tone="rose">tampered rows {r.broken_rows?.join(', ')}</Badge>}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Modal>
  )
}

function ExhibitPicker() {
  const nav = useNavigate()
  const [q, setQ] = useState('')
  const [scan, setScan] = useState(false)
  const { data } = useApi(() => api.get(`/api/exhibits${qs({ q })}`), [q])
  const codes = useMemo(() => (data || []).map((e) => e.exhibit_number), [data])
  return (
    <Card title="Select an exhibit" actions={<Button size="sm" variant="secondary" onClick={() => setScan(true)}><ScanLine className="h-4 w-4" />Scan</Button>}>
      <div className="relative mb-3 max-w-md"><Search className="absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" /><input className="input pl-8" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search exhibits…" /></div>
      {!data ? <Spinner /> : !data.length ? <Empty>No exhibits visible to your role.</Empty> : (
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((e) => (
            <Link key={e.id} to={`/custody/${e.id}`} className="rounded-lg border border-slate-200 p-3 hover:border-sky-400 hover:bg-sky-50">
              <div className="font-mono text-xs font-medium text-sky-700">{e.exhibit_number}</div>
              <div className="text-sm">{e.make} {e.model} <span className="text-slate-400">· {e.category}</span></div>
              <div className="mt-1 flex items-center gap-1.5 text-xs text-slate-500"><Link2 className="h-3 w-3" />{e.custody_events} custody events · {titleCase(e.status)}</div>
            </Link>
          ))}
        </div>
      )}
      <ScannerModal open={scan} onClose={() => setScan(false)} candidates={codes} onResult={(ex) => { setScan(false); nav(`/custody/${ex.id}`) }} />
    </Card>
  )
}

export default function Custody() {
  const { exhibitId } = useParams()
  const { user, config } = useAuth()
  const [modal, setModal] = useState(null)
  const { data, error, loading, reload } = useApi(() => (exhibitId ? api.get(`/api/exhibits/${exhibitId}/custody`) : Promise.resolve(null)), [exhibitId])
  const canVerify = user.perms.includes('custody.verify') || user.perms.includes('audit.read')
  const header = (
    <PageHeader title="Chain of Custody & Live Hash Verification" subtitle="Append-only, SHA-256 hash-chained custody record per exhibit"
      actions={canVerify && <Button variant="dark" onClick={() => setModal('verify')}><ShieldCheck className="h-4 w-4" />Verify entire chain</Button>} />
  )
  if (!exhibitId) return <div>{header}<ExhibitPicker /><VerifyAllModal open={modal === 'verify'} onClose={() => setModal(null)} /></div>
  if (loading && !data) return <div>{header}<Spinner /></div>
  if (error) return <div>{header}<ErrorBanner error={error} /></div>
  const ex = data.exhibit
  const canHandoff = user.perms.includes('custody.write') && ex.status !== 'released' &&
    (['LAB_MANAGER', 'CUSTODIAN'].includes(user.role) || String(ex.current_holder_id) === String(user.id))

  const tamper = async () => {
    if (!window.confirm('TEST MODE: modify the first custody row directly in the database (as DB owner, bypassing the app) to demonstrate tamper detection? Run the reset script afterwards to restore.')) return
    await api.post(`/api/test/tamper/${ex.id}`); toast('Row modified behind the application — re-verifying…', 'rose'); reload()
  }

  return (
    <div>
      {header}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        {ex.has_photo && <AuthImage src={`/api/exhibits/${ex.id}/photo`} alt={ex.exhibit_number} className="h-24 w-32 shrink-0 rounded-lg border border-slate-200 object-cover" />}
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2"><span className="font-mono text-lg font-semibold">{ex.exhibit_number}</span><Badge tone={ex.status === 'in_vault' ? 'emerald' : ex.status === 'checked_out' ? 'amber' : 'slate'}>{titleCase(ex.status)}</Badge>{!ex.seal_intact && <Badge tone="rose">seal broken</Badge>}</div>
          <div className="text-sm text-slate-500">{titleCase(ex.category)} · {ex.make} {ex.model} · S/N {ex.serial_imei || '—'} · Seal {ex.tamper_seal_no || '—'}</div>
          <div className="text-sm text-slate-500">Case <span className="font-mono">{ex.case_number}</span> · {[ex.vault, ex.rack, ex.shelf, ex.locker].filter(Boolean).join(' / ')} · Holder: {ex.holder_name ? `${ex.holder_name} (${ex.holder_badge})` : '—'}</div>
        </div>
        <div className="flex flex-wrap gap-2">
          {canHandoff && <Button onClick={() => setModal('handoff')}><ArrowRightLeft className="h-4 w-4" />Handoff</Button>}
          <Button variant="secondary" onClick={() => api.download(`/api/exhibits/${ex.id}/custody.pdf`, `CoC_${ex.exhibit_number}.pdf`).then(() => toast('Court-ready PDF exported'))}><FileDown className="h-4 w-4" />Export CoC PDF</Button>
          {config?.test_mode && (user.perms.includes('command.read') || user.perms.includes('audit.read')) && <Button variant="ghost" onClick={tamper} title="Test mode only"><FlaskConical className="h-4 w-4" />Simulate tamper</Button>}
        </div>
      </div>

      <IntegrityBanner verified={data.verified} rows={data.events.length} broken={data.broken_rows} />

      <Card className="mt-5" title={`Custody timeline (${data.events.length} events)`}>
        <ol className="relative space-y-5 border-l-2 border-slate-200 pl-6">
          {data.events.map((e, i) => {
            const ok = e.link_ok && e.hash_ok
            return (
              <li key={e.id} className="relative">
                <span className={`absolute -left-[33px] grid h-6 w-6 place-items-center rounded-full text-[10px] font-bold text-white ${ok ? 'bg-emerald-500' : 'bg-rose-600'}`}>{i + 1}</span>
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Badge tone="sky">{titleCase(e.action)}</Badge>
                  <span className="text-slate-700">{e.from_name ? `${e.from_name} (${e.from_badge})` : '—'} → {e.to_name ? `${e.to_name} (${e.to_badge})` : e.action === 'release' ? 'External recipient' : '—'}</span>
                  <span className="text-xs text-slate-400">{utc(e.event_at)}</span>
                  {ok ? <Badge tone="emerald"><CheckCircle2 className="h-3 w-3" />row verified</Badge> : <Badge tone="rose"><XCircle className="h-3 w-3" />{!e.hash_ok ? 'hash mismatch' : 'broken link'}</Badge>}
                </div>
                <div className="mt-1 text-sm text-slate-600">{e.location}{e.notes && ` — ${e.notes}`}</div>
                <div className="mt-1 text-xs text-slate-500">Releasing PIN {e.releasing_pin_ok ? '✓' : '—'} · Receiving PIN {e.receiving_pin_ok ? '✓' : '—'} · recorded by {e.recorded_by_name} ({e.recorded_by_badge})</div>
                <div className="mt-1.5 rounded bg-slate-50 p-2">
                  <div className="hash">prev&nbsp; {e.prev_row_hash}</div>
                  <div className="hash">row&nbsp;&nbsp; {e.row_hash}</div>
                  {!e.hash_ok && <div className="hash !text-rose-600">recomputed {e.recomputed_hash}</div>}
                </div>
              </li>
            )
          })}
        </ol>
      </Card>
      {ex.case_id && (
        <Card className="mt-5" title={`Images of ${ex.exhibit_number}`}>
          <CaseGallery caseId={ex.case_id} exhibitFilter={ex.id}
            canAdd={['worklog.create', 'forensics.write', 'exhibits.write'].some((p) => user.perms.includes(p))} />
        </Card>
      )}
      {modal === 'handoff' && <HandoffModal open onClose={() => setModal(null)} data={data} onDone={reload} />}
      <VerifyAllModal open={modal === 'verify'} onClose={() => setModal(null)} />
    </div>
  )
}
