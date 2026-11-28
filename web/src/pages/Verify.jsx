import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { ShieldCheck, ShieldX, ShieldAlert, Upload, Search, Loader2 } from 'lucide-react'
import { Emblem, useBrand } from '../components/Brand'

const fmt = (t) => (t ? new Date(t).toISOString().replace('T', ' ').slice(0, 16) + ' UTC' : '—')

function Result({ res }) {
  if (!res) return null
  if (res.error) return <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">{res.error}</div>
  const ok = res.match && res.current
  const warn = res.match && !res.current
  const Icon = ok ? ShieldCheck : warn ? ShieldAlert : ShieldX
  const tone = ok ? 'border-emerald-300 bg-emerald-50 text-emerald-900' : warn ? 'border-amber-300 bg-amber-50 text-amber-900' : 'border-rose-300 bg-rose-50 text-rose-900'
  return (
    <div className={`rounded-xl border-2 p-5 ${tone}`}>
      <div className="flex items-start gap-3">
        <Icon className="h-10 w-10 shrink-0" />
        <div>
          <div className="text-xl font-semibold">{ok ? 'Authentic and current' : warn ? `Authentic — ${res.report.status.toUpperCase()}` : 'Not verified'}</div>
          <p className="mt-1 text-sm">{res.message}</p>
        </div>
      </div>
      {res.report && (
        <dl className="mt-4 grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-2">
          <div><dt className="text-xs font-semibold uppercase opacity-70">Report</dt><dd className="font-mono">{res.report.report_number} · v{res.report.version}</dd></div>
          <div><dt className="text-xs font-semibold uppercase opacity-70">Case</dt><dd className="font-mono">{res.report.case_number}</dd></div>
          <div><dt className="text-xs font-semibold uppercase opacity-70">Examiner</dt><dd>{res.report.examiner}</dd></div>
          <div><dt className="text-xs font-semibold uppercase opacity-70">Authorised & issued</dt><dd>{res.report.issued_by} · {fmt(res.report.issued_at)}</dd></div>
          {res.report.withdrawn_reason && <div className="sm:col-span-2"><dt className="text-xs font-semibold uppercase opacity-70">Withdrawal reason</dt><dd>{res.report.withdrawn_reason}</dd></div>}
        </dl>
      )}
      <div className="mt-4 text-xs opacity-80">SHA-256 of the file checked: <span className="break-all font-mono">{res.sha256}</span></div>
    </div>
  )
}

export default function Verify() {
  const brand = useBrand()
  const { number } = useParams()
  const [q, setQ] = useState(number || '')
  const [lookup, setLookup] = useState(null)
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  const [drag, setDrag] = useState(false)
  const input = useRef(null)
  const wanted = new URLSearchParams(window.location.search).get('v')

  const find = async (n) => {
    if (!n.trim()) return
    setLookup(null)
    const r = await fetch(`/api/verify/${encodeURIComponent(n.trim().toUpperCase())}`)
    setLookup(r.ok ? await r.json() : { error: (await r.json()).detail?.message || 'Not found' })
  }
  useEffect(() => { if (number) find(number) }, [number]) // eslint-disable-line react-hooks/exhaustive-deps

  const check = async (file) => {
    if (!file) return
    setBusy(true); setRes(null)
    try {
      const fd = new FormData(); fd.append('file', file)
      const r = await fetch('/api/verify', { method: 'POST', body: fd })
      setRes(r.ok ? await r.json() : { error: 'Verification service error' })
    } catch { setRes({ error: 'Could not reach the verification service' }) } finally { setBusy(false) }
  }

  return (
    <div className="min-h-screen bg-slate-100">
      <header className="border-b-4 border-gold-400 bg-navy-900 text-white">
        <div className="mx-auto flex max-w-3xl items-center gap-3 px-4 py-4">
          <Emblem size={52} />
          <div><div className="font-semibold">{brand.org}</div><div className="text-sm text-gold-300">{brand.unit}</div></div>
        </div>
      </header>
      <main className="mx-auto max-w-3xl space-y-5 px-4 py-8">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Verify a forensic report</h1>
          <p className="mt-1 text-sm text-slate-600">Check that a report issued by the laboratory is genuine and has not been altered. The file is checked by its SHA-256 fingerprint; its contents are not stored.</p>
        </div>

        <div onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); check(e.dataTransfer.files?.[0]) }}
          onClick={() => input.current?.click()}
          className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition ${drag ? 'border-sky-500 bg-sky-50' : 'border-slate-300 bg-white hover:border-sky-400'}`}>
          {busy ? <Loader2 className="mx-auto h-8 w-8 animate-spin text-sky-600" /> : <Upload className="mx-auto h-8 w-8 text-slate-400" />}
          <div className="mt-2 font-medium text-slate-800">Drop the report PDF here, or click to choose a file</div>
          <div className="text-xs text-slate-500">Any change to the file, even one character, will fail verification.</div>
          <input ref={input} type="file" accept="application/pdf" className="hidden" onChange={(e) => check(e.target.files?.[0])} />
        </div>
        <Result res={res} />

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="text-sm font-semibold text-slate-800">Look up a report number</div>
          <form onSubmit={(e) => { e.preventDefault(); find(q) }} className="mt-2 flex gap-2">
            <input className="input font-mono" value={q} onChange={(e) => setQ(e.target.value)} placeholder="GPS-CCU-CR-2026-0001" />
            <button className="inline-flex items-center gap-1.5 rounded-md bg-navy-900 px-4 text-sm font-medium text-white"><Search className="h-4 w-4" />Look up</button>
          </form>
          {lookup?.error && <p className="mt-3 text-sm text-rose-700">{lookup.error}</p>}
          {lookup?.versions && (
            <table className="mt-3 min-w-full text-sm">
              <thead><tr className="text-left text-xs uppercase text-slate-500"><th className="py-1">Version</th><th>Status</th><th>Issued</th><th>Registered SHA-256</th></tr></thead>
              <tbody>
                {lookup.versions.map((v) => (
                  <tr key={v.version} className={`border-t border-slate-100 ${String(v.version) === wanted ? 'bg-sky-50' : ''}`}>
                    <td className="py-1.5 font-mono">v{v.version}</td>
                    <td><span className={`rounded-full px-2 py-0.5 text-xs font-medium ${v.status === 'issued' ? 'bg-emerald-100 text-emerald-800' : v.status === 'withdrawn' ? 'bg-rose-100 text-rose-800' : 'bg-amber-100 text-amber-800'}`}>{v.status === 'issued' ? 'Current' : v.status}</span></td>
                    <td className="text-xs">{fmt(v.issued_at)}</td>
                    <td className="max-w-[16rem] break-all font-mono text-[11px] text-slate-500">{v.sha256}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <p className="text-center text-xs text-slate-400">{brand.org} · {brand.unit} · Report verification service</p>
      </main>
    </div>
  )
}
