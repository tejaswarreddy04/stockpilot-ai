import { Component, lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { api, setCsrf, inr, num, pct, statusColor, catColor } from './api'
import Chart from './components/Chart'
import { Badge, Btn, Card, Err, H, Loading } from './components/ui'
import { LayoutDashboard, ScanSearch, Compass, LineChart, Bot, Target, Hourglass, Wallet, TrendingDown, Bell, CheckCheck, History, FlaskConical, ShieldAlert, IndianRupee, Database, Lock, Activity, Sun, Moon, LogOut, Eye } from 'lucide-react'

const PortfolioView = lazy(() => import('./pages/Views').then(m => ({ default: m.PortfolioView })))
const AlertsView = lazy(() => import('./pages/Views').then(m => ({ default: m.AlertsView })))
const NotificationsView = lazy(() => import('./pages/Views').then(m => ({ default: m.NotificationsView })))
const ApprovalsView = lazy(() => import('./pages/Views').then(m => ({ default: m.ApprovalsView })))
const BacktestView = lazy(() => import('./pages/Views').then(m => ({ default: m.BacktestView })))
const CapitalView = lazy(() => import('./pages/Views').then(m => ({ default: m.CapitalView })))
const RiskView = lazy(() => import('./pages/Views').then(m => ({ default: m.RiskView })))
const MarketView = lazy(() => import('./pages/Views').then(m => ({ default: m.MarketView })))
const SecurityView = lazy(() => import('./pages/Views').then(m => ({ default: m.SecurityView })))
const AiView = lazy(() => import('./pages/Views').then(m => ({ default: m.AiView })))
const ExplorerView = lazy(() => import('./pages/Views').then(m => ({ default: m.ExplorerView })))
const HistoryView = lazy(() => import('./pages/Views').then(m => ({ default: m.HistoryView })))

type Page = 'dashboard'|'scanner'|'explorer'|'stock'|'ai'|'buy'|'wait'|'portfolio'|'alerts'|'notifications'|'approvals'|'history'|'backtest'|'risk'|'capital'|'market'|'security'
const NAV: [Page, string, any][] = [
  ['dashboard','Dashboard',LayoutDashboard],['scanner','Stock Scanner',ScanSearch],['explorer','Stock Explorer',Compass],
  ['ai','AI Assistant',Bot],['buy','Buy Opportunities',Target],['wait','Wait for Entry',Hourglass],
  ['portfolio','My Portfolio',Wallet],['alerts','Sell Alerts',TrendingDown],['notifications','Notifications',Bell],
  ['approvals','Approval Centre',CheckCheck],['history','Trade History',History],['backtest','Backtesting',FlaskConical],
  ['risk','Risk Management',ShieldAlert],['capital','Capital Settings',IndianRupee],['market','Market Data',Database],['security','Security',Lock],
]

class PageBoundary extends Component<any, { err: string | null }> {
  state = { err: null as string | null }
  static getDerivedStateFromError(e: any) { return { err: String(e?.message || e) } }
  componentDidCatch(e: any) { console.error('Page error', e) }
  render() {
    if (this.state.err) return <div className="rounded-xl bg-red-100 dark:bg-red-950 text-red-800 dark:text-red-200 p-4"><div className="font-bold">Something went wrong on this page</div><div className="text-sm mt-1">{this.state.err}</div><button className="mt-3 px-3 py-2 rounded-lg bg-red-600 text-white text-sm" onClick={() => this.setState({ err: null })}>Try again</button></div>
    return this.props.children
  }
}

export default function App() {
  const [user, setUser] = useState<any>(null); const [csrfReady, setCsrfReady] = useState(false)
  const [page, setPage] = useState<Page>('dashboard'); const [symbol, setSymbol] = useState('RELIANCE')
  const [dark, setDark] = useState(true); const [toastMsg, setToastMsg] = useState<{ t: string, err?: boolean } | null>(null)
  const [authStatus, setAuthStatus] = useState<any>(null); const [critCount, setCritCount] = useState(0)
  const toast = useCallback((t: string, err = false) => { setToastMsg({ t, err }); setTimeout(() => setToastMsg(null), 6000) }, [])
  const go = useCallback((p: string, sym?: string) => { if (sym) setSymbol(sym); setPage(p as Page); window.scrollTo(0, 0) }, [])

  useEffect(() => { document.documentElement.classList.toggle('dark', dark) }, [dark])
  useEffect(() => { api('/api/auth/status').then(setAuthStatus).catch(() => {}); api('/api/auth/me').then(d => { setUser(d.user); setCsrf(d.csrf_token); setCsrfReady(true) }).catch(() => setCsrfReady(true)) }, [])
  useEffect(() => {
    if (!user) return
    const h = () => api('/api/notifications?unread_only=true&limit=20').then(d => { setCritCount(d.critical_unread || 0); const crit = (d.items || []).find((x: any) => x.category === 'CRITICAL'); if (crit && 'Notification' in window && Notification.permission === 'granted') new Notification(`StockPilot: ${crit.symbol} ${crit.title}`, { body: crit.message }) }).catch(() => {})
    h(); const id = setInterval(h, 120000); return () => clearInterval(id)
  }, [user, page])

  if (!csrfReady) return <div className="min-h-screen grid place-items-center bg-white dark:bg-slate-950 text-slate-900 dark:text-white"><Loading t="Starting StockPilot AI…" /></div>
  if (!user) return <Login onDone={(u: any, csrf: string) => { setUser(u); setCsrf(csrf) }} status={authStatus} dark={dark} toggleDark={() => setDark(!dark)} toast={toast} />

  const logout = async () => { try { await api('/api/auth/logout', { method: 'POST' }) } catch {} setCsrf(null); setUser(null) }

  return <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 flex">
    <aside className="hidden md:flex flex-col w-60 shrink-0 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 gap-1 sticky top-0 h-screen overflow-y-auto">
      <div className="mb-3"><div className="text-xl font-black">StockPilot <span className="text-emerald-500">AI</span></div><div className="text-xs text-slate-500">Paper-trading decision terminal · NSE/BSE</div></div>
      {NAV.map(([p, label, Icon]) => <button key={p} onClick={() => go(p)} className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-left ${page === p || (p === 'scanner' && page === 'stock') ? 'bg-emerald-600 text-white' : 'hover:bg-slate-100 dark:hover:bg-slate-800'}`}><Icon size={17} />{label}{p === 'notifications' && critCount > 0 && <Badge className="bg-red-600 text-white ml-auto">{critCount}</Badge>}{p === 'alerts' && critCount > 0 && <Badge className="bg-red-600 text-white ml-auto">!</Badge>}</button>)}
      <div className="mt-auto pt-4 border-t border-slate-200 dark:border-slate-700 text-sm"><div className="text-xs text-slate-500 truncate">{user.email}</div><div className="flex gap-2 mt-2"><button onClick={() => setDark(!dark)} className="p-2 rounded-lg bg-slate-200 dark:bg-slate-800">{dark ? <Sun size={17} /> : <Moon size={17} />}</button><button onClick={logout} className="flex items-center gap-1 px-2 py-2 rounded-lg bg-slate-200 dark:bg-slate-800 text-sm"><LogOut size={16} />Logout</button></div></div>
    </aside>
    <main className="flex-1 min-w-0 p-4 md:p-6">
      <div className="md:hidden flex items-center justify-between mb-3"><div className="font-black text-lg">StockPilot <span className="text-emerald-500">AI</span></div><div className="flex gap-2"><button onClick={() => setDark(!dark)} className="p-2 rounded-lg bg-slate-200 dark:bg-slate-800">{dark ? <Sun size={17} /> : <Moon size={17} />}</button><button onClick={logout} className="p-2 rounded-lg bg-slate-200 dark:bg-slate-800"><LogOut size={17} /></button></div></div>
      <select aria-label="Navigate" value={page} onChange={e => go(e.target.value)} className="md:hidden w-full mb-4 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2">{NAV.map(([p, l]) => <option key={p} value={p}>{l}</option>)}{page === 'stock' && <option value="stock">Stock: {symbol}</option>}</select>
      {toastMsg && <div className={`mb-3 rounded-lg px-3 py-2 text-sm ${toastMsg.err ? 'bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-200' : 'bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200'}`}>{toastMsg.t}</div>}
      <PageBoundary key={page + symbol}><Suspense fallback={<Loading t="Loading page…" />}>
        {page === 'dashboard' && <Dashboard go={go} />}
        {page === 'scanner' && <Scanner go={go} toast={toast} />}
        {page === 'stock' && <StockDetail symbol={symbol} go={go} toast={toast} dark={dark} />}
        {page === 'buy' && <Opportunities kind="buy" go={go} />}
        {page === 'wait' && <Opportunities kind="wait" go={go} />}
        {page === 'portfolio' && <PortfolioView go={go} toast={toast} />}
        {page === 'alerts' && <AlertsView go={go} toast={toast} />}
        {page === 'notifications' && <NotificationsView toast={toast} />}
        {page === 'approvals' && <ApprovalsView toast={toast} go={go} />}
        {page === 'history' && <HistoryView />}
        {page === 'backtest' && <BacktestView toast={toast} />}
        {page === 'risk' && <RiskView toast={toast} />}
        {page === 'capital' && <CapitalView toast={toast} />}
        {page === 'market' && <MarketView />}
        {page === 'security' && <SecurityView user={user} toast={toast} />}
        {page === 'ai' && <AiView toast={toast} />}
        {page === 'explorer' && <ExplorerView go={go} />}
      </Suspense></PageBoundary>
    </main>
  </div>
}

function Login({ onDone, status, dark, toggleDark, toast }: any) {
  const [email, setEmail] = useState(''); const [pw, setPw] = useState(''); const [confirmPw, setConfirmPw] = useState(''); const [err, setErr] = useState(''); const [busy, setBusy] = useState(false); const [mode, setMode] = useState<'login' | 'register' | 'forgot' | 'reset'>('login')
  const [challenge, setChallenge] = useState(''); const [mfaCode, setMfaCode] = useState('')
  const [resetToken, setResetToken] = useState(''); const [resetSent, setResetSent] = useState(false)
  useEffect(() => { if (status && !status.users_exist) setMode('register') }, [status])
  const submit = async (e: any) => { e.preventDefault(); setBusy(true); setErr(''); try {
    if (mode === 'forgot') {
      const d = await api('/api/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email }) })
      setResetSent(true)
      if (d.development_reset_token) setResetToken(d.development_reset_token)
      toast(d.message)
    }
    else if (mode === 'reset') {
      if (pw !== confirmPw) throw new Error('Passwords do not match')
      const d = await api('/api/auth/reset-password', { method: 'POST', body: JSON.stringify({ token: resetToken, new_password: pw }) })
      toast(d.message); setMode('login'); setPw(''); setConfirmPw(''); setResetToken(''); setResetSent(false)
    }
    else if (mode === 'register') {
      if (pw !== confirmPw) throw new Error('Passwords do not match')
      await api('/api/auth/register', { method: 'POST', body: JSON.stringify({ email, password: pw }) }); toast(status?.users_exist ? 'Account created — now log in' : 'Owner created — now log in'); setMode('login'); setPw(''); setConfirmPw('')
    }
    else { const d = await api('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password: pw }) });
      if (d.mfa_required) { setChallenge(d.mfa_challenge); toast(d.message || 'Enter your MFA code') }
      else { setCsrf(d.csrf_token); onDone(d.user, d.csrf_token) } }
  } catch (x: any) { setErr(x.message) } finally { setBusy(false) } }
  const submitMfa = async (e: any) => { e.preventDefault(); setBusy(true); setErr(''); try {
    const d = await api('/api/auth/mfa/verify', { method: 'POST', body: JSON.stringify({ challenge, code: mfaCode }) })
    setCsrf(d.csrf_token); onDone(d.user, d.csrf_token)
  } catch (x: any) { setErr(x.message) } finally { setBusy(false) } }
  return <div className={`${dark ? 'dark' : ''} min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-white grid place-items-center p-4`}>
    <button onClick={toggleDark} className="absolute top-4 right-4 p-2 rounded-lg bg-slate-200 dark:bg-slate-800">{dark ? <Sun size={18} /> : <Moon size={18} />}</button>
    <form onSubmit={submit} className="w-full max-w-md rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-6 shadow-xl">
      <div className="text-2xl font-black">StockPilot <span className="text-emerald-500">AI</span></div><p className="text-sm text-slate-500 mb-4">Personal paper-trading decision terminal for Indian markets. Real-money capital at launch: ₹0 · Default: PAPER.</p>
      <Err e={err} />
      {challenge ? <>
        <p className="text-sm mb-3">Password accepted. Enter the 6-digit code from your authenticator app — or a backup code (XXXX-XXXX).</p>
        <label className="text-sm block mb-4">MFA code<input required autoFocus value={mfaCode} onChange={e => setMfaCode(e.target.value)} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
        <Btn onClick={submitMfa} disabled={busy}>{busy ? 'Verifying…' : 'Verify & log in'}</Btn>
        <button type="button" onClick={() => { setChallenge(''); setMfaCode('') }} className="ml-3 text-sm underline">Back</button>
      </> : <>
      {mode === 'forgot' ? <>
        <p className="text-sm mb-3 text-slate-600 dark:text-slate-300">Enter your account email. We’ll send reset instructions; for local development, a reset token may appear below.</p>
        <label className="text-sm block mb-4">Email<input required type="email" value={email} onChange={e => setEmail(e.target.value)} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
        {resetSent && <p className="text-sm mb-3 text-emerald-600">Reset requested. Check your email or the development reset token below.</p>}
        {resetToken && <label className="text-sm block mb-3">Development reset token<input value={resetToken} onChange={e => setResetToken(e.target.value)} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>}
        {resetToken && <button type="button" onClick={() => setMode('reset')} className="mb-3 text-sm text-emerald-600 underline">Continue to set a new password</button>}
        <div><Btn disabled={busy}>{busy ? 'Working…' : 'Send reset instructions'}</Btn><button type="button" onClick={() => { setMode('login'); setResetSent(false) }} className="ml-3 text-sm underline">Back to login</button></div>
      </> : mode === 'reset' ? <>
        <p className="text-sm mb-3">Choose a new password. The reset token expires in 15 minutes.</p>
        <label className="text-sm block mb-3">Reset token<input required value={resetToken} onChange={e => setResetToken(e.target.value)} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
        <label className="text-sm block mb-3">New password (min 10 chars)<input required type="password" value={pw} onChange={e => setPw(e.target.value)} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
        <label className="text-sm block mb-4">Confirm new password<input required type="password" value={confirmPw} onChange={e => setConfirmPw(e.target.value)} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
        <Btn disabled={busy}>{busy ? 'Resetting…' : 'Reset password'}</Btn>
        <button type="button" onClick={() => setMode('login')} className="ml-3 text-sm underline">Back to login</button>
      </> : <>
        <label className="text-sm block mb-3">Email<input required type="email" value={email} onChange={e => setEmail(e.target.value)} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
        <label className={`text-sm block ${mode === 'register' ? 'mb-3' : 'mb-4'}`}>Password (min 10 chars)<input required type="password" value={pw} onChange={e => setPw(e.target.value)} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
        {mode === 'register' && <label className="text-sm block mb-4">Confirm password<input required type="password" value={confirmPw} onChange={e => setConfirmPw(e.target.value)} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>}
        <div className="flex items-center gap-3">
          <Btn disabled={busy}>{busy ? 'Working…' : mode === 'register' ? 'Create account' : 'Log in'}</Btn>
          {mode === 'login' && <button type="button" onClick={() => { setMode('forgot'); setErr(''); setResetSent(false) }} className="text-sm text-emerald-600 underline">Forgot password?</button>}
        </div>
      </>}
      </>}
      {(mode === 'login' || mode === 'register') && status?.registration_open && <button type="button" onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setErr(''); setConfirmPw('') }} className="mt-4 text-sm underline">{mode === 'login' ? 'Create a new account' : 'Back to login'}</button>}
      <p className="text-xs text-slate-500 mt-4">{status?.registration_open ? 'New account registration is currently enabled.' : 'Public registration is disabled. Use the owner CLI for additional accounts.'}</p>
    </form></div>
}

function ProviderBanner({ p }: any) {
  if (!p) return null
  return <div className={`rounded-xl px-4 py-3 text-sm font-medium ${p.is_demo ? 'bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200 border border-amber-400' : 'bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200'}`}>
    {p.is_demo ? <>DEMO MODE — synthetic deterministic data ({p.source}), <b>not live market data</b>. Configure a legitimate provider (Market Data page) for live/delayed feeds.</> : <>Live provider: {p.source} · {p.delay_note}</>} <span className="opacity-70">· last provider date {p.last_updated}</span>
  </div>
}

function Dashboard({ go }: any) {
  const [d, setD] = useState<any>(null); const [notes, setNotes] = useState<any[]>([]); const [err, setErr] = useState('')
  useEffect(() => { api('/api/dashboard').then(setD).catch(e => setErr(e.message)); api('/api/notifications?category=CRITICAL&limit=5').then(x => setNotes(x.items)).catch(() => {}) }, [])
  if (!d) return err ? <Err e={err} /> : <Loading t="Loading dashboard (scheduled data only — no continuous scanning)…" />
  const s = d.portfolio_summary
  return <div className="space-y-4">
    <ProviderBanner p={d.provider} />
    {d.kill_switch?.enabled && <div className="rounded-xl bg-red-600 text-white px-4 py-3 font-bold">KILL SWITCH ACTIVE — {d.kill_switch.reason || 'recommendations/approvals blocked'} (Risk Management)</div>}
    <div className="grid md:grid-cols-4 gap-3">
      {[['Available capital (cash)', inr(d.capital.available_cash), 'capital'], ['Portfolio value', inr(s.portfolio_value), 'portfolio'], ['Unrealized P&L', inr(s.unrealized_pnl), 'portfolio'], ['Realized P&L', inr(s.realized_pnl), 'history'], ['Pending approvals', String(d.pending_approvals), 'approvals'], ['Critical unread alerts', String(d.critical_unread), 'notifications'], ['Open positions', `${s.open_positions}/${d.capital.max_open_positions}`, 'portfolio'], ['Data freshness', d.last_provider_update ? new Date(d.last_provider_update).toLocaleString('en-IN') : 'run a scan / open a stock', 'scanner']].map(([k, v, p]: any) => <button key={k} onClick={() => go(p)} className="text-left"><Card><div className="text-xs text-slate-500">{k}</div><div className="text-xl font-bold break-words">{v}</div></Card></button>)}
    </div>
    <div className="grid lg:grid-cols-2 gap-4">
      <Card><div className="flex justify-between"><H>Top BUY opportunities</H><Btn tone="ghost" onClick={() => go('scanner')}>Run scanner</Btn></div>
        {d.top_opportunities?.length ? d.top_opportunities.map((o: any) => <button key={o.symbol} onClick={() => go('stock', o.symbol)} className="w-full text-left py-2 border-b border-slate-100 dark:border-slate-800 flex justify-between"><span><b>{o.symbol}</b> <span className="text-slate-500 text-sm">{o.name}</span></span><span><Badge className="bg-emerald-600 text-white">{o.score}/100</Badge> <span className="text-sm">{o.strategy}</span></span></button>) : <p className="text-sm text-slate-500">No BUY_CANDIDATE in the last scan. Scheduled/manual scans only — open Stock Scanner and run (bounded, paginated) for fresh results. WAIT is never shown as BUY here.</p>}
      </Card>
      <Card><div className="flex justify-between"><H>Urgent exit alerts</H><Btn tone="ghost" onClick={() => go('alerts')}>Exit monitor</Btn></div>
        {notes.length ? notes.map((n: any) => <div key={n.id} className="py-2 border-b border-slate-100 dark:border-slate-800"><Badge className={catColor(n.category)}>{n.category}</Badge> <b>{n.symbol}</b> <span className="text-sm">{n.title}</span><div className="text-xs text-slate-500">{n.data_freshness}</div></div>) : <p className="text-sm text-slate-500">No CRITICAL notifications. Evaluate exits from Sell Alerts / Portfolio positions.</p>}
      </Card>
    </div>
  </div>
}

function Scanner({ go, toast }: any) {
  const [rows, setRows] = useState<any[]>([]); const [busy, setBusy] = useState(false); const [err, setErr] = useState(''); const [offset, setOffset] = useState(0); const [at, setAt] = useState(''); const [prov, setProv] = useState<any>(null)
  const run = async (off: number) => { setBusy(true); setErr(''); try { const d = await api('/api/scanner/run', { method: 'POST', body: JSON.stringify({ limit: 50, offset: off }) }); setRows(d.results); setAt(d.at); setProv(d.provider); setOffset(off) } catch (e: any) { setErr(e.message) } finally { setBusy(false) } }
  useEffect(() => { api('/api/scanner/results').then(d => { if (d.results?.length) { setRows(d.results); setAt(d.at); setProv(d.provider) } else run(0) }).catch(() => run(0)) }, [])
  return <div className="space-y-4"><div className="flex flex-wrap justify-between gap-2"><H>Stock Scanner (manual/scheduled, bounded)</H><div className="flex gap-2"><Btn tone="ghost" onClick={() => run(Math.max(0, offset - 50))} disabled={offset === 0 || busy}>Previous 50</Btn><Btn tone="ghost" onClick={() => run(offset + 50)} disabled={busy}>Next 50</Btn><Btn onClick={() => run(offset)} disabled={busy}><ScanSearch size={16} className="inline mr-1" />{busy ? 'Scanning…' : 'Re-run scan'}</Btn></div></div>
    <ProviderBanner p={prov} /><Err e={err} /><p className="text-xs text-slate-500">Last scan {at || '—'} · Low-resource mode scans at most 50 symbols per run sequentially — never the whole universe continuously. Score ≥85 Excellent · 75–84 Strong · 65–74 Watchlist · 50–64 Weak · &lt;50 Reject. A high score alone never triggers BUY.</p>
    {busy && rows.length === 0 ? <Loading t="Scanning eligible liquid stocks…" /> : rows.length === 0 ? <Card>Click “Re-run scan”.</Card> :
      <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-700">{['Rank','Symbol','Score','Class','Status','Strategy','Price','Trigger','Stop','Target','R:R','RSI','Vol×'].map(h => <th key={h} className="py-2 pr-3">{h}</th>)}</tr></thead><tbody>
        {rows.map((r: any, i: number) => <tr key={r.symbol} className="border-b border-slate-100 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-900"><td className="py-2 pr-3">{i + 1}</td><td><button className="font-bold underline" onClick={() => go('stock', r.symbol)}>{r.symbol}</button><div className="text-xs text-slate-500">{r.name} · {r.sector}</div></td><td className="font-bold">{r.score}</td><td>{r.classification}</td><td><Badge className={statusColor(r.status)}>{r.status.replaceAll('_', ' ')}</Badge></td><td>{r.strategy}</td><td>{inr(r.price)}</td><td>{inr(r.entry_trigger)}</td><td>{inr(r.stop_loss)}</td><td>{inr(r.target)}</td><td>{r.risk_reward ?? '—'}</td><td>{num(r.rsi, 1)}</td><td>{num(r.volume_ratio)}</td></tr>)}
      </tbody></table></div>}
  </div>
}

function Opportunities({ kind, go }: any) {
  const [d, setD] = useState<any>(null); const [err, setErr] = useState('')
  useEffect(() => { api(`/api/opportunities?kind=${kind}`).then(setD).catch(e => setErr(e.message)) }, [kind])
  return <div className="space-y-3"><H>{kind === 'buy' ? 'Buy Opportunities (BUY_CANDIDATE only)' : 'Wait for Entry (not buyable yet)'}</H><Err e={err} />
    {!d ? <Loading /> : d.items.length === 0 ? <Card>{kind === 'buy' ? 'No BUY_CANDIDATE in the last scan. Run Stock Scanner first — do not chase WAIT setups.' : 'No WAIT_FOR_ENTRY setups in the last scan.'}</Card> :
      d.items.map((r: any) => <button key={r.symbol} onClick={() => go('stock', r.symbol)} className="w-full text-left"><Card><div className="flex flex-wrap gap-2 items-center"><span className="font-bold text-lg">{r.symbol}</span><Badge className={statusColor(r.status)}>{r.status.replaceAll('_', ' ')}</Badge><Badge className="bg-slate-200 dark:bg-slate-700">{r.score}/100 · {r.strategy}</Badge><span className="text-sm text-slate-500">{r.name}</span></div><div className="text-sm mt-1">Price {inr(r.price)} · Trigger {inr(r.entry_trigger)} · Stop {inr(r.stop_loss)} · Target {inr(r.target)} · R:R {r.risk_reward ?? '—'}</div></Card></button>)}
  </div>
}

function StockDetail({ symbol, go, toast, dark }: any) {
  const [d, setD] = useState<any>(null); const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)
  const load = useCallback(() => { setErr(''); api(`/api/stocks/${symbol}`).then(setD).catch(e => setErr(e.message)) }, [symbol])
  useEffect(load, [load])
  if (!d) return err ? <div><Err e={err} /><Btn tone="ghost" onClick={() => go('explorer')}>Back to Explorer</Btn></div> : <Loading t={`Analysing ${symbol} from latest verified bars…`} />
  const ind = d.indicators; const ev = d.evaluation
  const createProposal = async (strategy: string) => { setBusy(true); try { const p = await api('/api/proposals', { method: 'POST', body: JSON.stringify({ symbol, side: 'BUY', strategy }) }); toast(`Proposal #${p.id} created for approval — qty ${p.quantity}, max planned loss ${inr(p.payload?.sizing?.max_planned_loss)}`); go('approvals') } catch (e: any) { toast(e.message, true) } finally { setBusy(false) } }
  const watch = async () => { try { await api(`/api/stocks/${symbol}/watch`, { method: 'POST' }); toast(`${symbol} added to watchlist`) } catch (e: any) { toast(e.message, true) } }
  const explain = async () => { setBusy(true); try { const r = await api('/api/ai/explain', { method: 'POST', body: JSON.stringify({ symbol }) }); toast(r.explanation.summary) } catch (e: any) { toast(e.message, true) } finally { setBusy(false) } }
  return <div className="space-y-4">
    <div className="flex flex-wrap gap-2 items-center justify-between"><div><button className="text-sm underline" onClick={() => go('explorer')}>← Explorer</button><h2 className="text-2xl font-black">{d.symbol} <span className="text-base font-normal text-slate-500">{d.name} · {d.exchange} · {d.sector}</span></h2></div><div className="flex gap-2"><Btn tone="ghost" onClick={watch}><Eye size={16} className="inline mr-1" />Watch</Btn><Btn tone="ghost" onClick={explain} disabled={busy}><Bot size={16} className="inline mr-1" />Explain with AI/template</Btn></div></div>
    <ProviderBanner p={d.provider} />
    {d.kill_switch?.enabled && <div className="rounded-xl bg-red-600 text-white px-4 py-2 font-bold">Kill switch active — new proposals blocked</div>}
    <div className="grid md:grid-cols-4 gap-3">
      {[['Score', `${d.score}/100 · ${d.classification}`], ['Status', ev.status.replaceAll('_', ' ')], ['Price', inr(ind.price)], ['Market regime', d.market_regime || '—'], ['RSI14', num(ind.rsi14, 1)], ['EMA20 / EMA50', `${inr(ind.ema20)} / ${inr(ind.ema50)}`], ['ATR14', inr(ind.atr14)], ['Volume ratio', num(ind.volume_ratio)]].map(([k, v]: any) => <Card key={k}><div className="text-xs text-slate-500">{k}</div><div className="font-bold break-words">{v}</div></Card>)}
    </div>
    <Card><H>Price chart + EMA20 (amber) / EMA50 (blue)</H><Chart bars={d.bars} dark={dark} /><div className="text-xs text-slate-500 mt-1">Source {d.provider.source} · last bar {ind.last_date} · {d.provider.delay_note} · indicators recomputed only on new bars (cached).</div></Card>
    <div className="grid lg:grid-cols-2 gap-4">
      <Card><H>Score breakdown (transparent, sums to 100)</H>{d.breakdown.map((b: any) => <div key={b.component} className="mb-3"><div className="flex justify-between text-sm"><span>{b.component}</span><b>{b.score}/{b.max}</b></div><div className="h-2 rounded bg-slate-200 dark:bg-slate-700"><div className="h-2 rounded bg-emerald-500" style={{ width: `${b.score / b.max * 100}%` }} /></div><ul className="text-xs text-slate-500 list-disc ml-5 mt-1">{b.reasons.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></div>)}
        <div className="text-sm mt-2 grid grid-cols-2 gap-1">
          {[['SMA20/50/200', `${num(ind.sma20,0)}/${num(ind.sma50,0)}/${num(ind.sma200,0)}`],['MACD / signal / hist', `${num(ind.macd)}/${num(ind.macd_signal)}/${num(ind.macd_hist)}`],['Bollinger U/M/L', `${num(ind.bb_upper,0)}/${num(ind.bb_mid,0)}/${num(ind.bb_lower,0)}`],['ADX14', num(ind.adx14,1)],['Support / Resistance', `${inr(ind.support)} / ${inr(ind.resistance)}`],['Swing H/L', `${inr(ind.swing_high)} / ${inr(ind.swing_low)}`],['RS vs Nifty50 (20d)', pct(ind.relative_strength_nifty50_20d_pct)],['RS vs Nifty500 (20d)', pct(ind.relative_strength_nifty500_20d_pct)],['Sector strength', num(ind.sector_strength,1)]].map(([k,v]:any)=><div key={k}><span className="text-slate-500">{k}: </span><b>{v}</b></div>)}
        </div></Card>
      <div className="space-y-4">
        {(ev.strategies || []).map((s: any) => <Card key={s.strategy} className={s.status === 'BUY_CANDIDATE' ? 'border-emerald-500' : ''}>
          <div className="flex flex-wrap gap-2 items-center"><H>{s.strategy}</H><Badge className={statusColor(s.status)}>{s.status.replaceAll('_', ' ')}</Badge></div>
          <div className="text-sm grid grid-cols-2 gap-1"><span>Trigger <b>{inr(s.entry_trigger)}</b></span><span>Current <b>{inr(s.current_price)}</b></span><span>Stop <b>{inr(s.stop_loss)}</b></span><span>Target <b>{inr(s.target)}</b></span><span>Risk/share <b>{inr(s.risk_per_share)}</b></span><span>R:R <b>{s.risk_reward}</b></span><span className="col-span-2">Holding: {s.holding_window}</span></div>
          <p className="text-sm mt-2"><b>Reasons:</b> {(s.reasons || []).join(' · ')}</p>
          {s.risks?.length > 0 && <p className="text-sm text-amber-700 dark:text-amber-300 mt-1"><b>Risks:</b> {s.risks.join(' · ')}</p>}
          <p className="text-sm mt-1"><b>Invalidation:</b> {(s.invalidation || []).join(' · ')}</p>
          {s.status === 'BUY_CANDIDATE' ? <div className="mt-3"><Btn onClick={() => createProposal(s.strategy)} disabled={busy || d.kill_switch?.enabled}>Create paper proposal…</Btn></div> : <p className="text-xs text-slate-500 mt-2">Not buyable: status is {s.status.replaceAll('_', ' ')} — wait for the trigger on fresh verified data.</p>}
        </Card>)}
        {d.sizing_example && <Card><H>Position sizing at your current capital</H>{d.sizing_example.valid ? <p className="text-sm">Qty <b>{d.sizing_example.quantity}</b> · capital {inr(d.sizing_example.capital_required)} · max planned loss {inr(d.sizing_example.max_planned_loss)}</p> : <p className="text-sm text-red-500">{d.sizing_example.reason}</p>}<ul className="list-disc ml-5 text-sm mt-1">{(d.sizing_example.explanation || []).map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></Card>}
      </div>
    </div>
    {d.position_context && <Card className="border-red-400"><H>Your position — exit monitor</H><p className="text-sm">Qty {d.position_context.position.quantity} · avg {inr(d.position_context.position.avg_price)} · stop {inr(d.position_context.position.stop_loss)} · target {inr(d.position_context.position.target)} · trailing {inr(d.position_context.position.trailing_stop)} · suggested trailing {inr(d.position_context.suggested_trailing_stop)} · held {d.position_context.position.sessions_held} sessions</p>
      {d.position_context.exit_alerts?.length ? d.position_context.exit_alerts.map((a: any, i: number) => <div key={i} className="mt-2 text-sm"><Badge className={catColor(a.category)}>{a.category} · {a.type}</Badge> {a.message} <b>{a.action}</b></div>) : <p className="text-sm mt-1">No exit rule triggered on latest bar.</p>}</Card>}
  </div>
}
