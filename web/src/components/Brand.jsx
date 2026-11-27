import { createContext, useContext, useEffect, useState } from 'react'

const DEFAULT = {
  org: 'Ghana Police Service',
  unit: 'Cybercrime Unit — Digital Forensics Laboratory',
  short: 'GPS Cybercrime Lab',
  classification: 'RESTRICTED — LAW ENFORCEMENT SENSITIVE',
  has_logo: false,
}
const BrandCtx = createContext(DEFAULT)
export const useBrand = () => useContext(BrandCtx)

export function BrandProvider({ children }) {
  const [brand, setBrand] = useState(DEFAULT)
  useEffect(() => {
    fetch('/api/branding').then((r) => r.json()).then((b) => {
      setBrand({ ...DEFAULT, ...b })
      document.title = `${b.short || DEFAULT.short} · CIMS`
    }).catch(() => {})
  }, [])
  return <BrandCtx.Provider value={brand}>{children}</BrandCtx.Provider>
}

/** Official crest if api/brand/logo.png is installed; otherwise a neutral placeholder emblem. */
export function Emblem({ size = 40, className = '' }) {
  const { has_logo, org } = useBrand()
  const [failed, setFailed] = useState(false)
  if (has_logo && !failed) {
    return <img src="/api/branding/logo" alt={`${org} crest`} width={size} height={size} onError={() => setFailed(true)} className={`shrink-0 object-contain ${className}`} style={{ width: size, height: size }} />
  }
  return (
    <div className={`grid shrink-0 place-items-center rounded-full border-2 border-gold-400 bg-navy-900 font-bold tracking-wide text-gold-400 ${className}`}
      style={{ width: size, height: size, fontSize: size * 0.3 }} title="Install the official crest at api/brand/logo.png">
      GPS
    </div>
  )
}
