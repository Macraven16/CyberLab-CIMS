const KEY = 'cims.session'

export function getSession() {
  try { return JSON.parse(localStorage.getItem(KEY) || 'null') } catch { return null }
}
export function setSession(s) {
  try { s ? localStorage.setItem(KEY, JSON.stringify(s)) : localStorage.removeItem(KEY) } catch { /* ignore */ }
}

export class ApiError extends Error {
  constructor(status, code, message) { super(message); this.status = status; this.code = code }
}

async function request(method, path, body, { raw = false, form = false } = {}) {
  const s = getSession()
  const headers = {}
  if (s?.token) headers.Authorization = `Bearer ${s.token}`
  let payload
  if (form) payload = body
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body) }
  const res = await fetch(path, { method, headers, body: payload })
  if (raw && res.ok) return res
  let data = null
  const text = await res.text()
  try { data = text ? JSON.parse(text) : null } catch { data = text }
  if (!res.ok) {
    const d = data?.detail
    let msg = typeof d === 'string' ? d : d?.message
    if (Array.isArray(d)) msg = d.map((x) => `${x.loc?.slice(-1)[0]}: ${x.msg}`).join('; ')
    if (res.status === 401 && path !== '/api/auth/login') { setSession(null); window.dispatchEvent(new Event('cims:logout')) }
    throw new ApiError(res.status, d?.code || `HTTP_${res.status}`, msg || res.statusText)
  }
  return data
}

export const api = {
  get: (p) => request('GET', p),
  post: (p, b) => request('POST', p, b ?? {}),
  put: (p, b) => request('PUT', p, b ?? {}),
  patch: (p, b) => request('PATCH', p, b ?? {}),
  del: (p) => request('DELETE', p),
  upload: (p, formData) => request('POST', p, formData, { form: true }),
  async download(p, fallbackName) {
    const res = await request('GET', p, undefined, { raw: true })
    const blob = await res.blob()
    const cd = res.headers.get('Content-Disposition') || ''
    const name = (cd.match(/filename="?([^"]+)"?/) || [])[1] || fallbackName
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 2000)
  },
  async blobUrl(p) {
    const res = await request('GET', p, undefined, { raw: true })
    return URL.createObjectURL(await res.blob())
  },
}

export const qs = (o) => {
  const p = new URLSearchParams()
  Object.entries(o).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '' && v !== false) p.set(k, v) })
  const s = p.toString()
  return s ? `?${s}` : ''
}
