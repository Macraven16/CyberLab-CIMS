import { useEffect, useMemo, useState } from 'react'
import { Camera, ChevronLeft, ChevronRight, ImagePlus, Lock, ShieldCheck, X } from 'lucide-react'
import { api } from '../lib/api'
import { bytes, utc } from '../lib/fmt'
import { Badge, Button, Empty, ErrorBanner, Field, Modal, Spinner, toast, useApi } from './ui'

// Object-URL cache so thumbnails survive re-renders and live refreshes without refetching.
const cache = new Map()
function useAuthImage(src) {
  const [url, setUrl] = useState(() => cache.get(src) || null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    if (!src) return
    if (cache.has(src)) { setUrl(cache.get(src)); return }
    let live = true
    api.blobUrl(src).then((u) => { cache.set(src, u); if (live) setUrl(u) }, () => live && setFailed(true))
    return () => { live = false }
  }, [src])
  return { url, failed }
}

export function AuthImage({ src, alt, className = '' }) {
  const { url, failed } = useAuthImage(src)
  if (failed) return <div className={`flex items-center justify-center bg-slate-100 text-xs text-slate-400 ${className}`}>Image unavailable</div>
  if (!url) return <div className={`animate-pulse bg-slate-100 ${className}`} />
  return <img src={url} alt={alt} className={className} loading="lazy" />
}

/** Upload one or more images to a case (also used by the new-case wizard). Returns the stored records. */
export async function uploadCaseImages(caseId, files, { source = 'Other', caption = '', exhibitId = '' } = {}) {
  const fd = new FormData()
  for (const f of files) fd.append('files', f)
  fd.append('source', source)
  fd.append('caption', caption)
  if (exhibitId) fd.append('exhibit_id', exhibitId)
  return api.upload(`/api/cases/${caseId}/images`, fd)
}

export const IMAGE_SOURCES = ['Cellebrite UFED', 'Cellebrite Physical Analyzer', 'Magnet AXIOM', 'MSAB XRY', 'Oxygen Forensic Detective',
  'Exterro FTK Imager', 'Autopsy', 'Wireshark', 'Scene photograph', 'Exhibit photograph', 'Screenshot (decoded chat)', 'Other']

export function ImagePicker({ files, setFiles }) {
  const previews = useMemo(() => files.map((f) => URL.createObjectURL(f)), [files])
  useEffect(() => () => previews.forEach((u) => URL.revokeObjectURL(u)), [previews])
  return (
    <div>
      <label className="flex cursor-pointer flex-col items-center justify-center gap-1 rounded-lg border-2 border-dashed border-slate-300 p-5 text-sm text-slate-500 hover:border-gold-400 hover:bg-gold-300/10">
        <ImagePlus className="h-6 w-6 text-slate-400" />
        <span><b className="text-slate-700">Choose images</b> or take a photo</span>
        <span className="text-xs text-slate-400">JPEG, PNG, WebP · tool screenshots, exhibit or scene photos</span>
        <input type="file" accept="image/jpeg,image/png,image/webp,image/gif" capture="environment" multiple className="hidden"
          onChange={(e) => { setFiles([...files, ...Array.from(e.target.files || [])]); e.target.value = '' }} />
      </label>
      {files.length > 0 && (
        <div className="mt-3 grid grid-cols-4 gap-2 sm:grid-cols-6">
          {files.map((f, i) => (
            <div key={i} className="group relative aspect-square overflow-hidden rounded-md border border-slate-200">
              <img src={previews[i]} alt={f.name} className="h-full w-full object-cover" />
              <button type="button" onClick={() => setFiles(files.filter((_, j) => j !== i))}
                className="absolute right-1 top-1 rounded-full bg-black/60 p-0.5 text-white opacity-0 group-hover:opacity-100"><X className="h-3 w-3" /></button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function UploadModal({ open, onClose, caseId, caseNumber, exhibits, onDone }) {
  const [files, setFiles] = useState([])
  const [source, setSource] = useState('Cellebrite UFED')
  const [caption, setCaption] = useState('')
  const [exhibitId, setExhibitId] = useState('')
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    setBusy(true); setErr(null)
    try {
      const r = await uploadCaseImages(caseId, files, { source, caption, exhibitId })
      toast(`${r.length} image${r.length > 1 ? 's' : ''} added · SHA-256 recorded`)
      setFiles([]); setCaption(''); onDone(); onClose()
    } catch (x) { setErr(x) } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={`Add images — ${caseNumber}`} wide>
      <ErrorBanner error={err} onClose={() => setErr(null)} />
      <div className="space-y-4">
        <ImagePicker files={files} setFiles={setFiles} />
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Source / tool"><select className="input" value={source} onChange={(e) => setSource(e.target.value)}>{IMAGE_SOURCES.map((s) => <option key={s}>{s}</option>)}</select></Field>
          <Field label="Exhibit (optional)"><select className="input" value={exhibitId} onChange={(e) => setExhibitId(e.target.value)}>
            <option value="">Whole case</option>{exhibits.map((x) => <option key={x.id} value={x.id}>{x.exhibit_number} · {x.make} {x.model}</option>)}</select></Field>
        </div>
        <Field label="Caption" hint="What the image shows — e.g. 'UFED summary page for E01, logical extraction'"><input className="input" value={caption} onChange={(e) => setCaption(e.target.value)} /></Field>
        <p className="flex items-center gap-1.5 text-xs text-slate-500"><ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />Images are hashed (SHA-256/MD5) on the server and become part of the case record. They cannot be edited or deleted afterwards.</p>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} loading={busy} disabled={!files.length}><ImagePlus className="h-4 w-4" />Add {files.length || ''} image{files.length === 1 ? '' : 's'}</Button>
        </div>
      </div>
    </Modal>
  )
}

function Lightbox({ items, index, setIndex }) {
  const it = items[index]
  useEffect(() => {
    const key = (e) => {
      if (e.key === 'ArrowRight') setIndex((i) => Math.min(items.length - 1, i + 1))
      if (e.key === 'ArrowLeft') setIndex((i) => Math.max(0, i - 1))
      if (e.key === 'Escape') setIndex(null)
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [items.length, setIndex])
  if (!it) return null
  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-navy-950/95 p-4" onClick={() => setIndex(null)}>
      <div className="flex items-center justify-between text-sm text-slate-200" onClick={(e) => e.stopPropagation()}>
        <div className="flex flex-wrap items-center gap-2"><Badge tone="amber">{it.source}</Badge><span className="font-mono">{it.exhibit_number || it.case_number}</span><span className="text-slate-400">{index + 1} / {items.length}</span></div>
        <button onClick={() => setIndex(null)} className="rounded p-1 hover:bg-white/10"><X className="h-5 w-5" /></button>
      </div>
      <div className="relative flex min-h-0 flex-1 items-center justify-center py-3">
        {index > 0 && <button onClick={(e) => { e.stopPropagation(); setIndex(index - 1) }} className="absolute left-0 rounded-full bg-white/10 p-2 text-white hover:bg-white/20"><ChevronLeft className="h-6 w-6" /></button>}
        <div onClick={(e) => e.stopPropagation()} className="flex max-h-full max-w-full"><AuthImage src={it.src} alt={it.caption} className="max-h-[72vh] max-w-full rounded object-contain shadow-2xl" /></div>
        {index < items.length - 1 && <button onClick={(e) => { e.stopPropagation(); setIndex(index + 1) }} className="absolute right-0 rounded-full bg-white/10 p-2 text-white hover:bg-white/20"><ChevronRight className="h-6 w-6" /></button>}
      </div>
      <div className="mx-auto w-full max-w-4xl rounded-lg bg-white/5 p-3 text-xs text-slate-300" onClick={(e) => e.stopPropagation()}>
        <div className="text-sm text-white">{it.caption || '—'}</div>
        <div className="mt-1">{it.by} · {utc(it.at)}{it.size ? ` · ${bytes(it.size)}` : ''}</div>
        {it.sha256 && <div className="mt-1 break-all font-mono text-[11px] text-slate-400">SHA-256 {it.sha256}</div>}
      </div>
    </div>
  )
}

const FILTERS = [['all', 'All'], ['exhibit', 'Exhibit photos'], ['tool', 'Extraction tools'], ['scene', 'Scene & screenshots']]
const isTool = (s) => !['Scene photograph', 'Exhibit photograph', 'Screenshot (decoded chat)', 'Other'].includes(s)

/** Case image gallery: exhibit intake photographs + images officers added (tool screenshots, scene photos). */
export function CaseGallery({ caseId, canAdd, exhibitFilter }) {
  const { data, error, loading, reload } = useApi(() => api.get(`/api/cases/${caseId}/images`), [caseId])
  const [filter, setFilter] = useState('all')
  const [open, setOpen] = useState(null)
  const [upload, setUpload] = useState(false)

  const items = useMemo(() => {
    if (!data) return []
    const ex = data.exhibits.filter((x) => x.has_photo).map((x) => ({
      key: `ex-${x.id}`, kind: 'exhibit', src: `/api/exhibits/${x.id}/photo`, source: 'Intake photograph', exhibit_id: x.id,
      exhibit_number: x.exhibit_number, caption: `${x.make} ${x.model} · seal ${x.tamper_seal_no}`, by: 'Evidence custodian', at: x.created_at }))
    const im = data.images.map((f) => ({
      key: f.id, kind: isTool(f.source) ? 'tool' : f.source === 'Exhibit photograph' ? 'exhibit' : 'scene', src: `/api/images/${f.id}`,
      source: f.source || 'Image', exhibit_id: f.exhibit_id, exhibit_number: f.exhibit_number, case_number: data.case_number,
      caption: f.caption, by: `${f.uploaded_by_name} (${f.uploaded_by_badge})`, at: f.uploaded_at, sha256: f.sha256, size: f.size_bytes }))
    return [...ex, ...im].filter((i) => (filter === 'all' || i.kind === filter) && (!exhibitFilter || i.exhibit_id === exhibitFilter))
  }, [data, filter, exhibitFilter])

  if (error) return <ErrorBanner error={error} />
  if (loading && !data) return <Spinner />
  const total = data.exhibits.filter((x) => x.has_photo).length + data.images.length
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {!exhibitFilter && (
          <div className="flex rounded-md ring-1 ring-slate-300">
            {FILTERS.map(([k, l]) => (
              <button key={k} onClick={() => setFilter(k)} className={`px-2.5 py-1 text-xs first:rounded-l-md last:rounded-r-md ${filter === k ? 'bg-navy-900 text-white' : 'bg-white text-slate-600 hover:bg-slate-50'}`}>{l}</button>
            ))}
          </div>
        )}
        <span className="text-xs text-slate-400">{total} image{total === 1 ? '' : 's'}</span>
        <div className="ml-auto">
          {canAdd && !data.locked && <Button size="sm" onClick={() => setUpload(true)}><Camera className="h-3.5 w-3.5" />Add images</Button>}
          {canAdd && data.locked && <span className="flex items-center gap-1 text-xs text-slate-400"><Lock className="h-3.5 w-3.5" />Case closed to new images</span>}
        </div>
      </div>
      {items.length === 0 ? <Empty>No images yet{canAdd && !data.locked ? ' — add extraction-tool screenshots or photos with “Add images”.' : '.'}</Empty> : (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {items.map((it, i) => (
            <button key={it.key} onClick={() => setOpen(i)} className="group overflow-hidden rounded-lg border border-slate-200 bg-white text-left shadow-sm transition hover:-translate-y-0.5 hover:border-gold-400 hover:shadow-md">
              <AuthImage src={it.src} alt={it.caption} className="aspect-[4/3] w-full object-cover" />
              <div className="p-2">
                <div className="truncate text-[11px] font-semibold uppercase tracking-wide text-gold-500">{it.source}</div>
                <div className="truncate font-mono text-xs text-slate-700">{it.exhibit_number || 'Whole case'}</div>
                <div className="truncate text-[11px] text-slate-400">{utc(it.at)}</div>
              </div>
            </button>
          ))}
        </div>
      )}
      {open !== null && <Lightbox items={items} index={open} setIndex={setOpen} />}
      {upload && <UploadModal open onClose={() => setUpload(false)} caseId={caseId} caseNumber={data.case_number} exhibits={data.exhibits} onDone={reload} />}
    </div>
  )
}
