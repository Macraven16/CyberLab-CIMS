import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Plus, QrCode, ScanLine, Search, Radio, ClipboardList, Camera, Map } from 'lucide-react'
import { api, qs } from '../lib/api'
import { CATEGORIES, titleCase } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Card, Empty, ErrorBanner, Field, Modal, PageHeader, Spinner, Tabs, toast, useApi } from '../components/ui'
import { LabelModal, ScannerModal } from '../components/Labels'

function VaultSelector({ layout, value, onChange }) {
  const vaults = Object.keys(layout || {})
  const racks = Object.keys(layout?.[value.vault] || {})
  const shelves = Object.keys(layout?.[value.vault]?.[value.rack] || {})
  const lockers = layout?.[value.vault]?.[value.rack]?.[value.shelf] || []
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      <select className="input" value={value.vault} onChange={(e) => onChange({ vault: e.target.value, rack: '', shelf: '', locker: '' })}>{vaults.map((v) => <option key={v}>{v}</option>)}</select>
      <select className="input" value={value.rack} onChange={(e) => onChange({ ...value, rack: e.target.value, shelf: '', locker: '' })}><option value="">Rack…</option>{racks.map((v) => <option key={v}>{v}</option>)}</select>
      <select className="input" value={value.shelf} onChange={(e) => onChange({ ...value, shelf: e.target.value, locker: '' })} disabled={!value.rack}><option value="">Shelf…</option>{shelves.map((v) => <option key={v}>{v}</option>)}</select>
      <select className="input" value={value.locker} onChange={(e) => onChange({ ...value, locker: e.target.value })} disabled={!value.shelf}><option value="">Locker / Faraday…</option>{lockers.map((v) => <option key={v}>{v}</option>)}</select>
    </div>
  )
}

function RegisterModal({ open, onClose, onDone, layout }) {
  const { data: cases } = useApi(() => api.get('/api/cases'), [])
  const { data: users } = useApi(() => api.get('/api/users'), [])
  const [f, setF] = useState({ case_id: '', category: 'smartphone', make: '', model: '', serial_imei: '', description: '', tamper_seal_no: '', seal_intact: true, requires_faraday: true, submitted_by_id: '', submitting_pin: '', custodian_pin: '', notes: '' })
  const [loc, setLoc] = useState({ vault: 'Vault A', rack: '', shelf: '', locker: '' })
  const [photo, setPhoto] = useState(null)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const { user } = useAuth()
  const canLinkRequests = user.perms.includes('requests.items') || user.perms.includes('requests.read_all')
  const [declared, setDeclared] = useState([])
  const [itemId, setItemId] = useState('')
  useEffect(() => {
    setDeclared([]); setItemId('')
    if (canLinkRequests && f.case_id) api.get(`/api/requests/intake-items?case_id=${f.case_id}`).then(setDeclared).catch(() => {})
  }, [f.case_id, canLinkRequests])
  const pickDeclared = (id) => {
    setItemId(id)
    const it = declared.find((d) => d.id === id)
    if (it) setF({ ...f, category: it.category, make: it.make, model: it.model, serial_imei: it.serial_imei, tamper_seal_no: it.seal_no, description: it.description, requires_faraday: ['smartphone', 'tablet', 'sim_card'].includes(it.category) })
  }
  const faradayMismatch = f.requires_faraday && loc.locker && !loc.locker.startsWith('Faraday')

  const submit = async () => {
    setBusy(true); setErr(null)
    try {
      const ex = await api.post('/api/exhibits', { ...f, ...loc, request_item_id: itemId || null, rack: loc.rack || null, shelf: loc.shelf || null, locker: loc.locker || null, submitted_by_id: f.submitted_by_id || null, submitting_pin: f.submitting_pin || null })
      if (photo) { const fd = new FormData(); fd.append('file', photo); await api.upload(`/api/exhibits/${ex.id}/photo`, fd) }
      toast(`Registered ${ex.exhibit_number} — intake custody row hashed`)
      onDone(ex); onClose()
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title="Register exhibit (lab intake)" wide>
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Case" className="sm:col-span-2"><select className="input" value={f.case_id} onChange={set('case_id')}><option value="">Select case…</option>{(cases || []).filter((c) => c.status_group !== 'Finished').map((c) => <option key={c.id} value={c.id}>{c.case_number} · {c.title}</option>)}</select></Field>
        {declared.length > 0 && (
          <Field label="Declared item from agency request" className="sm:col-span-2" hint="Links the new exhibit to the requester's declared item so they can track its progress">
            <select className="input" value={itemId} onChange={(e) => pickDeclared(e.target.value)}>
              <option value="">Not from the request / undeclared item</option>
              {declared.map((d) => <option key={d.id} value={d.id}>{d.request_number} · item {d.item_no}: {titleCase(d.category)} {d.make} {d.model} {d.serial_imei && `· ${d.serial_imei}`}</option>)}
            </select>
          </Field>
        )}
        <Field label="Device category"><select className="input" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value, requires_faraday: ['smartphone', 'tablet', 'sim_card'].includes(e.target.value) })}>{CATEGORIES.map((c) => <option key={c} value={c}>{titleCase(c)}</option>)}</select></Field>
        <Field label="Serial / IMEI"><input className="input font-mono" value={f.serial_imei} onChange={set('serial_imei')} /></Field>
        <Field label="Make"><input className="input" value={f.make} onChange={set('make')} /></Field>
        <Field label="Model"><input className="input" value={f.model} onChange={set('model')} /></Field>
        <Field label="Tamper seal #"><input className="input font-mono" value={f.tamper_seal_no} onChange={set('tamper_seal_no')} placeholder="TS-30001" /></Field>
        <div className="flex flex-col justify-end gap-2 pb-1 text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" checked={f.seal_intact} onChange={set('seal_intact')} />Seal intact on arrival</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={f.requires_faraday} onChange={set('requires_faraday')} /><Radio className="h-4 w-4 text-violet-500" />Requires Faraday isolation</label>
        </div>
        {!f.seal_intact && <div className="rounded-lg bg-rose-50 p-2 text-xs text-rose-800 sm:col-span-2">A broken seal automatically raises a Nonconforming Work record (Clause 7.10) that blocks case closure until the Lab Manager resolves it.</div>}
        <Field label="Vault location (Vault → Rack → Shelf → Locker/Faraday)" className="sm:col-span-2">
          <VaultSelector layout={layout} value={loc} onChange={setLoc} />
          {faradayMismatch && <span className="mt-1 block text-xs text-amber-700">⚠ Device is flagged for Faraday storage but a standard locker is selected.</span>}
        </Field>
        <Field label="Description" className="sm:col-span-2"><input className="input" value={f.description} onChange={set('description')} /></Field>
        <Field label="Intake photo" className="sm:col-span-2"><input type="file" accept="image/*" className="text-sm" onChange={(e) => setPhoto(e.target.files?.[0] || null)} /><Camera className="ml-1 inline h-4 w-4 text-slate-400" /></Field>
        <div className="rounded-lg border border-slate-200 p-3 sm:col-span-2">
          <div className="label">Dual-party intake handoff (simulated PIN verification)</div>
          <div className="grid gap-2 sm:grid-cols-3">
            <select className="input" value={f.submitted_by_id} onChange={set('submitted_by_id')}><option value="">Submitting officer (optional)</option>{(users || []).filter((u) => ['DEFR', 'DES'].includes(u.role)).map((u) => <option key={u.id} value={u.id}>{u.badge_number} · {u.full_name}</option>)}</select>
            <input className="input" type="password" placeholder="Submitting officer PIN" value={f.submitting_pin} onChange={set('submitting_pin')} disabled={!f.submitted_by_id} />
            <input className="input" type="password" placeholder="Your custodian PIN" value={f.custodian_pin} onChange={set('custodian_pin')} />
          </div>
        </div>
      </div>
      <div className="mt-4 flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy} disabled={!f.case_id || f.custodian_pin.length < 4}>Register & hash intake</Button></div>
    </Modal>
  )
}

function BatchAuditModal({ open, onClose, candidates }) {
  const [codes, setCodes] = useState([])
  const [entry, setEntry] = useState('')
  const [result, setResult] = useState(null)
  const [err, setErr] = useState(null)
  const add = (c) => { const v = c.trim().toUpperCase(); if (v && !codes.includes(v)) setCodes([...codes, v]); setEntry('') }
  const run = async () => { setErr(null); try { setResult(await api.post('/api/custody/vault-audit', { codes })); toast('Vault audit recorded in chain of custody') } catch (x) { setErr(x) } }
  return (
    <Modal open={open} onClose={() => { onClose(); setCodes([]); setResult(null) }} title="Batch vault audit" wide>
      <ErrorBanner error={err} />
      {!result ? (
        <>
          <p className="mb-3 text-sm text-slate-600">Scan every exhibit physically present. Each scan appends a hash-chained <code>vault_audit</code> row; anything in the vault but not scanned is flagged.</p>
          <form onSubmit={(e) => { e.preventDefault(); add(entry) }} className="flex gap-2">
            <input autoFocus className="input font-mono" value={entry} onChange={(e) => setEntry(e.target.value)} placeholder="Scan or type code, press Enter" />
            <Button type="submit" variant="secondary">Add</Button>
            <Button type="button" variant="secondary" onClick={() => { const next = candidates.find((c) => !codes.includes(c)); if (next) add(next) }}><ScanLine className="h-4 w-4" />Simulate scan</Button>
          </form>
          <div className="mt-3 flex min-h-[48px] flex-wrap gap-1.5 rounded-lg bg-slate-50 p-2">
            {codes.length === 0 ? <span className="text-sm text-slate-400">No scans yet</span> : codes.map((c) => <Badge key={c} tone="sky">{c}</Badge>)}
          </div>
          <div className="mt-4 flex justify-end"><Button onClick={run} disabled={!codes.length}><ClipboardList className="h-4 w-4" />Record audit ({codes.length})</Button></div>
        </>
      ) : (
        <div className="space-y-3 text-sm">
          <div className="rounded-lg bg-emerald-50 p-3 text-emerald-800"><b>{result.found.length}</b> exhibit(s) verified present and logged.</div>
          {result.unknown_codes.length > 0 && <div className="rounded-lg bg-rose-50 p-3 text-rose-800">Unknown / released codes: {result.unknown_codes.join(', ')}</div>}
          {result.in_vault_not_scanned.length > 0 && <div className="rounded-lg bg-amber-50 p-3 text-amber-900"><b>{result.in_vault_not_scanned.length}</b> exhibit(s) recorded as in-vault were NOT scanned: <span className="font-mono text-xs">{result.in_vault_not_scanned.join(', ')}</span></div>}
        </div>
      )}
    </Modal>
  )
}

function VaultMap({ layout, occupied }) {
  const at = (v, r, s, l) => occupied.filter((o) => o.vault === v && o.rack === r && o.shelf === s && o.locker === l)
  return (
    <div className="space-y-5">
      {Object.entries(layout).map(([v, racks]) => (
        <div key={v}>
          <h4 className="mb-2 text-sm font-semibold text-slate-700">{v}</h4>
          <div className="grid gap-3 lg:grid-cols-2">
            {Object.entries(racks).map(([r, shelves]) => (
              <div key={r} className="rounded-lg border border-slate-200 p-3">
                <div className="mb-2 text-xs font-semibold uppercase text-slate-500">{r}</div>
                {Object.entries(shelves).map(([s, lockers]) => (
                  <div key={s} className="mb-2 flex items-start gap-2">
                    <span className="w-14 shrink-0 pt-1 text-xs text-slate-400">{s}</span>
                    <div className="flex flex-wrap gap-1.5">
                      {lockers.map((l) => {
                        const items = at(v, r, s, l)
                        const far = l.startsWith('Faraday')
                        return (
                          <div key={l} title={items.map((i) => i.exhibit_number).join('\n') || 'empty'}
                            className={`min-w-[84px] rounded px-2 py-1 text-[11px] ring-1 ${items.length ? (far ? 'bg-violet-100 ring-violet-300' : 'bg-sky-100 ring-sky-300') : 'bg-slate-50 text-slate-400 ring-slate-200'}`}>
                            <div className="font-medium">{l}</div>
                            <div>{items.length ? `${items.length} item${items.length > 1 ? 's' : ''}` : 'empty'}</div>
                          </div>
                        )
                      })}
                    </div>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

export default function Evidence() {
  const { user } = useAuth()
  const nav = useNavigate()
  const [q, setQ] = useState('')
  const [tab, setTab] = useState('inventory')
  const [modal, setModal] = useState(null)
  const [label, setLabel] = useState(null)
  const { data, error, loading, reload } = useApi(() => api.get(`/api/exhibits${qs({ q })}`), [q])
  const { data: vault, reload: reloadVault } = useApi(() => api.get('/api/vault/layout'), [])
  const canWrite = user.perms.includes('exhibits.write')
  const codes = useMemo(() => (data || []).filter((e) => e.status !== 'released').map((e) => e.exhibit_number), [data])

  return (
    <div>
      <PageHeader title="Evidence Inventory & Virtual Vault" subtitle="Exhibit register, vault coordinates, labels and scanner simulation"
        actions={<>
          <Button variant="secondary" onClick={() => setModal('scan')}><ScanLine className="h-4 w-4" />Scan</Button>
          {canWrite && <Button variant="secondary" onClick={() => setModal('audit')}><ClipboardList className="h-4 w-4" />Batch vault audit</Button>}
          {canWrite && <Button onClick={() => setModal('register')}><Plus className="h-4 w-4" />Register exhibit</Button>}
        </>} />
      <Tabs value={tab} onChange={setTab} tabs={[['inventory', 'Inventory'], ['vault', 'Vault map']]} />
      {tab === 'vault' ? (vault ? <Card><VaultMap layout={vault.layout} occupied={vault.occupied} /></Card> : <Spinner />) : (
        <Card bodyClass="p-0">
          <div className="border-b border-slate-100 p-3">
            <div className="relative max-w-md"><Search className="absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" /><input className="input pl-8" placeholder="Search exhibit #, serial/IMEI, make, case…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          </div>
          {error ? <div className="p-4"><ErrorBanner error={error} /></div> : loading && !data ? <Spinner /> : !data.length ? <div className="p-4"><Empty>No exhibits.</Empty></div> : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-100">
                <thead className="bg-slate-50"><tr><th className="th">Exhibit #</th><th className="th">Device</th><th className="th">Seal</th><th className="th">Location</th><th className="th">Status / holder</th><th className="th">CoC</th><th className="th"></th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {data.map((e) => (
                    <tr key={e.id} className="hover:bg-slate-50">
                      <td className="td whitespace-nowrap"><Link to={`/custody/${e.id}`} className="font-mono text-xs font-medium text-sky-700 hover:underline">{e.exhibit_number}</Link><div className="text-xs text-slate-400">{e.case_title}</div></td>
                      <td className="td"><div className="flex items-center gap-1.5">{titleCase(e.category)}{e.requires_faraday && <Badge tone="violet"><Radio className="h-3 w-3" />Faraday</Badge>}</div><div className="text-xs text-slate-500">{e.make} {e.model}</div><div className="font-mono text-[11px] text-slate-400">{e.serial_imei}</div></td>
                      <td className="td"><span className="font-mono text-xs">{e.tamper_seal_no}</span>{!e.seal_intact && <div><Badge tone="rose">broken</Badge></div>}</td>
                      <td className="td text-xs">{[e.vault, e.rack, e.shelf, e.locker].filter(Boolean).join(' / ')}</td>
                      <td className="td"><Badge tone={e.status === 'in_vault' ? 'emerald' : e.status === 'checked_out' ? 'amber' : 'slate'}>{titleCase(e.status)}</Badge>{e.holder_name && <div className="mt-0.5 text-xs text-slate-500">{e.holder_name} ({e.holder_badge})</div>}{e.reprocessing_status !== 'none' && <div className="mt-0.5"><Badge tone="rose">{e.reprocessing_status}</Badge></div>}</td>
                      <td className="td tabular-nums">{e.custody_events}</td>
                      <td className="td"><Button size="sm" variant="ghost" onClick={() => setLabel(e)}><QrCode className="h-4 w-4" />Label</Button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
      {modal === 'register' && <RegisterModal open onClose={() => setModal(null)} layout={vault?.layout} onDone={(ex) => { reload(); reloadVault(); api.get(`/api/exhibits/${ex.id}`).then(setLabel) }} />}
      <ScannerModal open={modal === 'scan'} onClose={() => setModal(null)} candidates={codes} onResult={(ex) => { setModal(null); nav(`/custody/${ex.id}`) }} />
      <BatchAuditModal open={modal === 'audit'} onClose={() => { setModal(null); reload() }} candidates={codes} />
      <LabelModal exhibit={label} onClose={() => setLabel(null)} />
    </div>
  )
}
