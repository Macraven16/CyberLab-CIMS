import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'

const POLL_MS = 5000

const VERB = {
  'case.create': 'opened a case', 'case.status': 'changed a case status', 'case.reassign_lead': 'reassigned a case',
  'case.assign_support': 'assigned an officer', 'case.image_add': 'added an image', 'case.submit_review': 'sent a case for review',
  'exhibit.register': 'registered an exhibit', 'exhibit.photo': 'photographed an exhibit', 'forensics.file_upload': 'uploaded a file',
  'ncw.raise': 'raised an NCW', 'ncw.resolve': 'resolved an NCW', 'request.submit': 'submitted a request', 'request.convert': 'converted a request',
}
export function describe(a) {
  if (!a) return ''
  const act = a.action || ''
  const v = VERB[act] || (act.startsWith('custody.') ? `recorded custody ${act.split('.')[1].replace('_', ' ')}`
    : act.startsWith('worklog.') ? 'logged work' : act.startsWith('review.') ? `recorded a review (${act.split('.')[1]})`
      : act.startsWith('court.') ? `court report: ${act.split('.')[1].replace('_', ' ')}` : act.replace('.', ' '))
  return `${a.full_name || a.badge_number || 'System'} ${v}`
}

/**
 * Polls /api/live while the tab is visible. When the fingerprint changes (anyone, on any desk, did something),
 * it fires `cims:changed`, and every mounted useApi() quietly refetches — so dashboards, registers, custody
 * timelines and galleries update without a reload.
 */
export function useLive() {
  const [state, setState] = useState({ ok: null, syncedAt: null, latest: null, pulse: 0 })
  const version = useRef(null)
  useEffect(() => {
    let timer
    let stopped = false
    const tick = async () => {
      if (document.visibilityState === 'visible') {
        try {
          const r = await api.get('/api/live')
          const changed = version.current !== null && version.current !== r.version
          version.current = r.version
          if (changed) window.dispatchEvent(new Event('cims:changed'))
          setState((s) => ({ ok: true, syncedAt: new Date(), latest: r.latest, pulse: changed ? s.pulse + 1 : s.pulse }))
        } catch {
          setState((s) => ({ ...s, ok: false }))
        }
      }
      if (!stopped) timer = setTimeout(tick, POLL_MS)
    }
    tick()
    const onVisible = () => { if (document.visibilityState === 'visible') { clearTimeout(timer); tick() } }
    document.addEventListener('visibilitychange', onVisible)
    return () => { stopped = true; clearTimeout(timer); document.removeEventListener('visibilitychange', onVisible) }
  }, [])
  return state
}

function since(d) {
  if (!d) return ''
  const s = Math.max(0, Math.round((Date.now() - new Date(d).getTime()) / 1000))
  if (s < 60) return `${s}s ago`
  if (s < 3600) return `${Math.round(s / 60)}m ago`
  if (s < 86400) return `${Math.round(s / 3600)}h ago`
  return `${Math.round(s / 86400)}d ago`
}

export function LiveBadge({ live }) {
  const [, force] = useState(0)
  useEffect(() => { const t = setInterval(() => force((n) => n + 1), 1000); return () => clearInterval(t) }, [])
  const ok = live.ok !== false
  return (
    <div className="rounded-md border border-navy-800 bg-navy-950/40 px-3 py-2 text-[11px] leading-snug">
      <div className="flex items-center gap-1.5">
        <span className="relative flex h-2 w-2">
          {ok && <span key={live.pulse} className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />}
          <span className={`relative inline-flex h-2 w-2 rounded-full ${ok ? 'bg-emerald-400' : 'bg-rose-500'}`} />
        </span>
        <span className={`font-semibold uppercase tracking-wider ${ok ? 'text-emerald-300' : 'text-rose-300'}`}>{ok ? 'Live' : 'Offline'}</span>
        <span className="ml-auto text-slate-500">{live.syncedAt ? `synced ${since(live.syncedAt)}` : 'connecting…'}</span>
      </div>
      {live.latest && (
        <div className="mt-1 text-slate-400" title={new Date(live.latest.at).toUTCString()}>
          <span className="text-slate-300">{describe(live.latest)}</span> · {since(live.latest.at)}
        </div>
      )}
    </div>
  )
}
