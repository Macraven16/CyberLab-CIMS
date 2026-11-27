export const utc = (ts) => {
  if (!ts) return '—'
  const d = new Date(ts)
  return d.toISOString().replace('T', ' ').slice(0, 16) + ' UTC'
}
export const date = (ts) => (ts ? new Date(ts).toISOString().slice(0, 10) : '—')
export const ago = (ts) => {
  if (!ts) return 'never'
  const s = (Date.now() - new Date(ts).getTime()) / 1000
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}
export const daysSince = (ts) => (ts ? (Date.now() - new Date(ts).getTime()) / 86400000 : Infinity)
export const bytes = (n) => {
  if (n == null) return '—'
  if (n < 1024) return `${n} B`
  if (n < 1048576) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1048576).toFixed(1)} MB`
}
export const titleCase = (s) => (s || '').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())

export const STATUS_GROUP = {
  Intake: 'Pending', Queued: 'Pending', 'Pending Reprocessing': 'Pending',
  'In Examination': 'Ongoing', 'Peer Review': 'Ongoing',
  Completed: 'Finished', Released: 'Finished',
}
export const GROUP_TONE = { Pending: 'amber', Ongoing: 'sky', Finished: 'emerald' }

export const ENTITY_TYPES = ['suspect', 'victim', 'witness', 'ip_address', 'crypto_wallet', 'email', 'phone', 'domain', 'other']
export const DISCIPLINES = ['mobile', 'computer', 'network', 'cloud']
export const CATEGORIES = ['smartphone', 'laptop', 'desktop', 'ssd', 'hdd', 'usb', 'tablet', 'sim_card', 'memory_card', 'other']
