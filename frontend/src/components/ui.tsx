export function Card({ children, className = '' }: any) { return <div className={`rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4 shadow-sm ${className}`}>{children}</div> }
export function H({ children }: any) { return <h3 className="font-semibold text-lg mb-2">{children}</h3> }
export function Btn({ children, onClick, tone = 'primary', disabled }: any) {
  const c = tone === 'danger' ? 'bg-red-600 hover:bg-red-500 text-white' : tone === 'ghost' ? 'bg-slate-200 dark:bg-slate-700 hover:opacity-90' : tone === 'warn' ? 'bg-amber-500 hover:bg-amber-400 text-black' : 'bg-emerald-600 hover:bg-emerald-500 text-white'
  return <button onClick={onClick} disabled={disabled} className={`px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-40 ${c}`}>{children}</button>
}
export function Badge({ children, className = '' }: any) { return <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-semibold ${className}`}>{children}</span> }
export function Err({ e }: any) { return e ? <div className="mb-3 rounded-lg bg-red-100 dark:bg-red-950 text-red-800 dark:text-red-200 px-3 py-2 text-sm">{String(e.message || e)}</div> : null }
export function Loading({ t = 'Loading…' }: any) { return <div className="py-10 text-center text-slate-500">{t}</div> }
