import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { FileText, UserRound, Building2, Link2, Lock, FileDown, History } from 'lucide-react'
import { api, qs } from '../lib/api'
import { utc } from '../lib/fmt'
import { useAuth } from '../App'
import { Badge, Button, Card, Empty, ErrorBanner, Field, PageHeader, Spinner, toast, useApi } from '../components/ui'

const today = () => new Date().toISOString().slice(0, 10)
const daysAgo = (n) => new Date(Date.now() - n * 86400000).toISOString().slice(0, 10)

function ReportCard({ icon: Icon, title, desc, children }) {
  return (
    <Card>
      <div className="mb-4 flex gap-3">
        <div className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-navy-900 text-gold-400"><Icon className="h-5 w-5" /></div>
        <div><h3 className="font-semibold text-slate-900">{title}</h3><p className="text-sm text-slate-500">{desc}</p></div>
      </div>
      {children}
    </Card>
  )
}

function useGenerate(onDone) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const run = async (path, name) => {
    setBusy(true); setErr(null)
    try { await api.download(path, name); toast('Report generated and downloaded'); onDone?.() } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return { busy, err, setErr, run }
}

export function CaseReportForm({ catalog, caseId: fixedCase, onDone }) {
  const { data: cases } = useApi(() => (fixedCase ? Promise.resolve([]) : api.get('/api/cases')), [fixedCase])
  const [caseId, setCaseId] = useState(fixedCase || '')
  const sections = catalog.case.sections
  const [picked, setPicked] = useState(sections.filter((s) => s.allowed).map((s) => s.key))
  const g = useGenerate(onDone)
  return (
    <div className="space-y-3">
      <ErrorBanner error={g.err} onClose={() => g.setErr(null)} />
      {!fixedCase && (
        <Field label="Case">
          <select className="input" value={caseId} onChange={(e) => setCaseId(e.target.value)}>
            <option value="">Select a case you can see…</option>
            {(cases || []).map((c) => <option key={c.id} value={c.id}>{c.case_number} · {c.title} ({c.status})</option>)}
          </select>
        </Field>
      )}
      <div>
        <span className="label">Sections (standard template)</span>
        <div className="grid gap-1.5 sm:grid-cols-2">
          {sections.map((s) => (
            <label key={s.key} className={`flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-sm ${s.allowed ? 'border-slate-200' : 'border-dashed border-slate-200 text-slate-400'}`}>
              <input type="checkbox" disabled={!s.allowed} checked={picked.includes(s.key)}
                onChange={(e) => setPicked(e.target.checked ? [...picked, s.key] : picked.filter((k) => k !== s.key))} />
              {s.label}{!s.allowed && <Lock className="ml-auto h-3.5 w-3.5" title="Restricted for your role" />}
            </label>
          ))}
        </div>
        {sections.some((s) => !s.allowed) && <p className="mt-1 text-xs text-slate-400">Locked sections contain forensic findings and are restricted for your role.</p>}
      </div>
      <div className="flex justify-end">
        <Button loading={g.busy} disabled={!caseId || !picked.length} onClick={() => g.run(`/api/reports/case/${caseId}.pdf${qs({ sections: picked.join(',') })}`, 'case-report.pdf')}>
          <FileDown className="h-4 w-4" />Generate case report
        </Button>
      </div>
    </div>
  )
}

export default function Reports() {
  const { user } = useAuth()
  const [params] = useSearchParams()
  const { data: catalog, error } = useApi(() => api.get('/api/reports/catalog'), [])
  const history = useApi(() => api.get('/api/reports/history'), [])
  const { data: officers } = useApi(() => api.get('/api/users'), [])
  const [from, setFrom] = useState(daysAgo(30))
  const [to, setTo] = useState(today())
  const [officer, setOfficer] = useState('')
  const act = useGenerate(history.reload)
  const lab = useGenerate(history.reload)
  useEffect(() => { if (params.get('case')) document.getElementById('case-report')?.scrollIntoView() }, [params])

  if (error) return <ErrorBanner error={error} />
  if (!catalog) return <Spinner />
  return (
    <div>
      <PageHeader title="Reports" subtitle={`Generate official, branded PDF reports — every report is stamped with your badge (${user.badge_number}), a unique reference and recorded in the audit log.`} />
      <div className="grid gap-5 xl:grid-cols-2">
        {catalog.case.allowed && (
          <div id="case-report">
            <ReportCard icon={FileText} title="Case report" desc="Standard template for any case visible to you. Pick the sections to include.">
              <CaseReportForm catalog={catalog} caseId={params.get('case') || undefined} onDone={history.reload} />
            </ReportCard>
          </div>
        )}
        <div className="space-y-5">
          <ReportCard icon={UserRound} title="Officer activity report" desc="Hours, work-log entries, assignments, custody events and competence for a period.">
            <ErrorBanner error={act.err} onClose={() => act.setErr(null)} />
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="From"><input type="date" className="input" value={from} max={to} onChange={(e) => setFrom(e.target.value)} /></Field>
              <Field label="To"><input type="date" className="input" value={to} min={from} max={today()} onChange={(e) => setTo(e.target.value)} /></Field>
              {catalog.activity.any_officer && (
                <Field label="Officer" className="sm:col-span-2">
                  <select className="input" value={officer} onChange={(e) => setOfficer(e.target.value)}>
                    <option value="">Myself ({user.badge_number})</option>
                    {(officers || []).filter((o) => o.id !== user.id).map((o) => <option key={o.id} value={o.id}>{o.badge_number} · {o.full_name} · {o.role}</option>)}
                  </select>
                </Field>
              )}
            </div>
            <div className="mt-3 flex justify-end">
              <Button loading={act.busy} onClick={() => act.run(`/api/reports/activity.pdf${qs({ date_from: from, date_to: to, user_id: officer })}`, 'activity-report.pdf')}><FileDown className="h-4 w-4" />Generate activity report</Button>
            </div>
          </ReportCard>
          {catalog.lab.allowed && (
            <ReportCard icon={Building2} title="Lab management summary" desc="Caseload, officer workload, stale cases, calibration, competence, NCW and custody integrity.">
              <ErrorBanner error={lab.err} onClose={() => lab.setErr(null)} />
              <div className="flex justify-end"><Button variant="dark" loading={lab.busy} onClick={() => lab.run('/api/reports/lab.pdf', 'lab-summary.pdf')}><FileDown className="h-4 w-4" />Generate lab summary</Button></div>
            </ReportCard>
          )}
          {catalog.custody.allowed && (
            <ReportCard icon={Link2} title="Chain of custody record" desc="Court-ready per-exhibit custody export with full SHA-256 hash chain.">
              <div className="flex justify-end"><Link to="/custody"><Button variant="secondary">Choose exhibit →</Button></Link></div>
            </ReportCard>
          )}
        </div>
      </div>

      <Card className="mt-5" title={<span className="flex items-center gap-2"><History className="h-4 w-4" />{catalog.activity.any_officer ? 'Recently generated reports (all officers)' : 'My recently generated reports'}</span>} bodyClass="p-0">
        {!history.data ? <Spinner /> : !history.data.length ? <div className="p-4"><Empty>No reports generated yet.</Empty></div> : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100">
              <thead className="bg-slate-50"><tr><th className="th">Generated (UTC)</th><th className="th">Report</th><th className="th">Officer</th><th className="th">Reference</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {history.data.map((h) => (
                  <tr key={h.id}>
                    <td className="td whitespace-nowrap text-xs">{utc(h.at)}</td>
                    <td className="td"><Badge tone="sky">{{ 'report.case': 'Case report', 'report.activity': 'Activity report', 'report.lab': 'Lab summary', 'custody.export_pdf': 'Chain of custody' }[h.action] || h.action}</Badge>{h.detail?.case_number && <span className="ml-2 font-mono text-xs">{h.detail.case_number}</span>}</td>
                    <td className="td whitespace-nowrap">{h.full_name} <span className="font-mono text-xs text-slate-400">{h.badge_number}</span></td>
                    <td className="td font-mono text-xs text-slate-500">{h.detail?.reference || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
