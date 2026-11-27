import { useEffect, useRef, useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import JsBarcode from 'jsbarcode'
import { Printer, ScanLine, Zap } from 'lucide-react'
import { api } from '../lib/api'
import { Button, ErrorBanner, Modal } from './ui'

export function Barcode({ value, height = 40 }) {
  const ref = useRef(null)
  useEffect(() => {
    if (ref.current && value) JsBarcode(ref.current, value, { format: 'CODE128', height, fontSize: 11, margin: 0, displayValue: true })
  }, [value, height])
  return <svg ref={ref} />
}

export function LabelModal({ exhibit, onClose }) {
  if (!exhibit) return null
  return (
    <Modal open onClose={onClose} title={`Evidence label — ${exhibit.exhibit_number}`}>
      <div className="print-area mx-auto w-[360px] rounded-lg border-2 border-slate-900 bg-white p-3 text-slate-900">
        <div className="flex items-center justify-between border-b border-slate-900 pb-1 text-[10px] font-bold uppercase tracking-wider">
          <span>CyberLab Digital Evidence</span><span>{exhibit.requires_faraday ? 'FARADAY' : 'STANDARD'}</span>
        </div>
        <div className="mt-2 flex gap-3">
          <QRCodeSVG value={exhibit.exhibit_number} size={96} level="M" />
          <div className="min-w-0 text-[11px] leading-tight">
            <div className="font-mono text-sm font-bold">{exhibit.exhibit_number}</div>
            <div>Case: <b>{exhibit.case_number}</b></div>
            <div>{exhibit.category} · {exhibit.make} {exhibit.model}</div>
            <div className="truncate">S/N: {exhibit.serial_imei || '—'}</div>
            <div>Seal: {exhibit.tamper_seal_no || '—'}</div>
            <div>Loc: {[exhibit.vault, exhibit.rack, exhibit.shelf, exhibit.locker].filter(Boolean).join(' / ')}</div>
          </div>
        </div>
        <div className="mt-2 flex justify-center"><Barcode value={exhibit.exhibit_number} height={34} /></div>
      </div>
      <p className="mt-3 text-center text-xs text-slate-500">Local mode renders the label in the browser — print to PDF or a desktop printer. Production swaps in Zebra ZPL templates.</p>
      <div className="mt-4 flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Close</Button><Button onClick={() => window.print()}><Printer className="h-4 w-4" />Print label</Button></div>
    </Modal>
  )
}

/** Simulated handheld scanner: keyboard-wedge input (scanners type + Enter) or a "Simulate Scan" picker. */
export function ScannerModal({ open, onClose, onResult, title = 'Scan exhibit barcode / QR', candidates = [] }) {
  const [code, setCode] = useState('')
  const [err, setErr] = useState(null)
  const input = useRef(null)
  useEffect(() => { if (open) { setCode(''); setErr(null); setTimeout(() => input.current?.focus(), 50) } }, [open])
  const lookup = async (c) => {
    setErr(null)
    try { const ex = await api.get(`/api/exhibits/lookup/${encodeURIComponent(c.trim())}`); onResult(ex, c.trim()) } catch (x) { setErr(x) }
  }
  return (
    <Modal open={open} onClose={onClose} title={title}>
      <ErrorBanner error={err} />
      <div className="rounded-lg border-2 border-dashed border-sky-300 bg-sky-50 p-4 text-center">
        <ScanLine className="mx-auto h-8 w-8 text-sky-600" />
        <p className="mt-1 text-sm text-sky-800">Focus is in the field below — a USB/Bluetooth HID scanner types the code and presses Enter.</p>
        <form onSubmit={(e) => { e.preventDefault(); if (code.trim()) lookup(code) }} className="mt-3 flex gap-2">
          <input ref={input} className="input font-mono" value={code} onChange={(e) => setCode(e.target.value)} placeholder="CYB-2026-0001-E01" />
          <Button type="submit">Look up</Button>
        </form>
      </div>
      {candidates.length > 0 && (
        <div className="mt-4">
          <div className="label">Simulate scan</div>
          <div className="flex flex-wrap gap-1.5">
            {candidates.slice(0, 24).map((c) => (
              <button key={c} onClick={() => { setCode(c); lookup(c) }} className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-1 font-mono text-xs hover:border-sky-400 hover:bg-sky-50"><Zap className="h-3 w-3 text-amber-500" />{c}</button>
            ))}
          </div>
        </div>
      )}
    </Modal>
  )
}
