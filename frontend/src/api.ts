let csrfToken: string | null = null
export function setCsrf(t: string | null) { csrfToken = t }
export function getCsrf() { return csrfToken }
export const inr = (v: any) => v == null || isNaN(Number(v)) ? '—' : '₹' + Number(v).toLocaleString('en-IN', { maximumFractionDigits: 2 })
export const num = (v: any, d = 2) => v == null || isNaN(Number(v)) ? '—' : Number(v).toLocaleString('en-IN', { maximumFractionDigits: d })
export const pct = (v: any) => v == null ? '—' : `${Number(v).toFixed(2)}%`

const API_BASE: string = (import.meta as any).env?.VITE_API_BASE_URL || ''
export async function api<T = any>(path: string, opts: RequestInit = {}): Promise<T> {
  const method = (opts.method || 'GET').toUpperCase()
  const headers: Record<string, string> = { 'Content-Type': 'application/json', ...(opts.headers as any || {}) }
  if (method !== 'GET' && csrfToken) headers['X-CSRF-Token'] = csrfToken
  const res = await fetch(API_BASE + path, { credentials: 'include', ...opts, headers })
  const text = await res.text()
  let data: any = null
  try { data = text ? JSON.parse(text) : null } catch { data = text }
  if (!res.ok) {
    const msg = typeof data === 'object' && data?.detail ? (Array.isArray(data.detail) ? data.detail.map((x: any) => x.msg || JSON.stringify(x)).join('; ') : String(data.detail)) : `Request failed (${res.status})`
    throw new Error(msg)
  }
  return data as T
}
export const statusColor = (s: string) => s === 'BUY_CANDIDATE' ? 'bg-emerald-600 text-white' : s === 'WAIT_FOR_ENTRY' ? 'bg-amber-500 text-black' : s === 'AVOID' ? 'bg-red-600 text-white' : s === 'SELL_CANDIDATE' ? 'bg-red-700 text-white' : s === 'HOLD' ? 'bg-blue-600 text-white' : 'bg-slate-500 text-white'
export const catColor = (c: string) => c === 'CRITICAL' ? 'bg-red-600 text-white' : c === 'HIGH' ? 'bg-orange-500 text-black' : c === 'MEDIUM' ? 'bg-amber-400 text-black' : 'bg-slate-500 text-white'
