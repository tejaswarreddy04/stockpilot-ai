import { useEffect, useState } from 'react'
import { api, inr, num, pct, statusColor, catColor } from '../api'
import { AlertTriangle, Bell, Check, X, Shield, Calculator, FlaskConical, HeartPulse, Mail, Volume2, TrendingDown } from 'lucide-react'
import { Card, H, Btn, Badge, Err, Loading } from '../components/ui'

export function PortfolioView({ go, toast }: any) {
  const [data, setData] = useState<any>(null); const [err, setErr] = useState('')
  const load = () => { setErr(''); api('/api/portfolio').then(setData).catch(e => setErr(e.message)) }
  useEffect(() => { load() }, [])
  const createSell = async (symbol: string, qty: number) => { try { const p = await api('/api/proposals', { method: 'POST', body: JSON.stringify({ symbol, side: 'SELL', quantity: qty }) }); toast(`Sell proposal #${p.id} created — approve it in Approval Centre`); go('approvals') } catch (e: any) { toast(e.message, true) } }
  if (!data) return err ? <Err e={err} /> : <Loading t="Loading paper portfolio…" />
  const s = data.summary
  return <div className="space-y-4">
    <div className="flex flex-wrap gap-2 items-center justify-between"><H>My Portfolio (PAPER)</H><Btn tone="ghost" onClick={async () => { await api('/api/alerts/evaluate', { method: 'POST' }); toast('Exit rules evaluated on latest verified bars'); load() }}>Re-evaluate exits</Btn></div>
    <Err e={err} />
    <div className="grid md:grid-cols-4 gap-3">
      {[['Portfolio value', inr(s.portfolio_value)], ['Available cash', inr(s.available_cash)], ['Unrealized P&L', inr(s.unrealized_pnl)], ['Realized P&L', inr(s.realized_pnl)], ['Open risk', `${inr(s.open_risk)} (${pct(s.open_risk_pct_equity)} of equity)`], ['Positions', `${s.open_positions}/${s.max_open_positions}`], ['Sector exposure', Object.entries(s.sector_exposure).map(([k, v]: any) => `${k}: ${inr(v)}`).join(' · ') || '—']].map(([k, v]: any) => <Card key={k}><div className="text-xs text-slate-500">{k}</div><div className="text-lg font-semibold break-words">{v}</div></Card>)}
    </div>
    {data.positions.length === 0 ? <Card>No open paper positions. Create one only from a BUY_CANDIDATE in Stock Explorer / Scanner via Approval Centre.</Card> :
      <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-700">{['Symbol','Qty','Avg','Current','Value','P&L','Return','Stop','Target','Trail','Sessions','Exit status',''].map(h => <th key={h} className="py-2 pr-3">{h}</th>)}</tr></thead><tbody>
        {data.positions.map((p: any) => <tr key={p.id} className="border-b border-slate-100 dark:border-slate-800"><td className="py-2 pr-3 font-semibold"><button className="underline" onClick={() => go('stock', p.symbol)}>{p.symbol}</button><div className="text-xs text-slate-500 font-normal">{p.name} · {p.sector}</div></td><td>{p.quantity}</td><td>{inr(p.avg_price)}</td><td>{inr(p.current_price)}</td><td>{inr(p.current_value)}</td><td className={p.unrealized_pnl >= 0 ? 'text-emerald-600' : 'text-red-600'}>{inr(p.unrealized_pnl)}</td><td>{pct(p.return_pct)}</td><td>{inr(p.stop_loss)}</td><td>{inr(p.target)}</td><td>{inr(p.trailing_stop)}{p.suggested_trailing && p.suggested_trailing !== p.trailing_stop ? <div className="text-xs text-amber-600">suggested {inr(p.suggested_trailing)}</div> : null}</td><td>{p.sessions_held}</td><td>{p.exit_alerts?.length ? p.exit_alerts.map((a: any) => <Badge key={a.type} className={catColor(a.category)}>{a.type}</Badge>) : <Badge className="bg-slate-200 text-slate-700 dark:bg-slate-700">No exit alert</Badge>}</td><td><Btn tone="danger" onClick={() => createSell(p.symbol, p.quantity)}>Sell proposal</Btn></td></tr>)}
      </tbody></table></div>}
    <p className="text-xs text-slate-500">Paper ledger only — no real-money order is ever sent by this app. Exit alerts are recommendations to review, never automatic sales.</p>
  </div>
}

export function AlertsView({ go, toast }: any) {
  const [pf, setPf] = useState<any>(null); const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)
  const load = () => api('/api/portfolio').then(setPf).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])
  const run = async () => { setBusy(true); try { const r = await api('/api/alerts/evaluate', { method: 'POST' }); toast(`Evaluation complete: ${r.created} new alert(s)`); load() } catch (e: any) { toast(e.message, true) } finally { setBusy(false) } }
  const alerts = (pf?.positions || []).flatMap((p: any) => (p.exit_alerts || []).map((a: any) => ({ ...a, symbol: p.symbol, qty: p.quantity, pnl: p.unrealized_pnl })))
  return <div className="space-y-4"><div className="flex justify-between items-center"><H>Sell Alerts & Exit Monitor</H><Btn onClick={run} disabled={busy}>{busy ? 'Evaluating…' : 'Evaluate exits now'}</Btn></div><Err e={err} />
    <Card><div className="flex gap-2"><AlertTriangle className="text-red-500" /><p className="text-sm">CRITICAL <b>SELL NOW</b> alerts fire only when a verified configured rule triggers (stop-loss hit, EMA50 two-close breakdown, etc.) on the latest provider bar — never from an AI guess. Provider latency is shown on each alert. Nothing is auto-sold.</p></div></Card>
    {!pf ? <Loading /> : alerts.length === 0 ? <Card>No exit alerts for current positions on latest bars. Monitoring rules: stop-loss, trailing stop, target, EMA20/50 breakdown, gap-down, volatility, time-exit (10–15 sessions & max holding).</Card> :
      alerts.map((a: any, i: number) => <Card key={i}><div className="flex flex-wrap gap-2 items-center"><Badge className={catColor(a.category)}>{a.category}</Badge><button className="font-bold underline" onClick={() => go('stock', a.symbol)}>{a.symbol}</button><span className="text-sm">qty {a.qty} · P&L {inr(a.pnl)} · price {inr(a.price)}</span></div><p className="mt-2 font-medium">{a.title}</p><p className="text-sm text-slate-600 dark:text-slate-300">{a.message}</p><p className="text-sm mt-1"><b>Next action:</b> {a.action}</p></Card>)}
  </div>
}

export function NotificationsView({ toast }: any) {
  const [items, setItems] = useState<any[]>([]); const [cat, setCat] = useState(''); const [unreadOnly, setUnreadOnly] = useState(false); const [prefs, setPrefs] = useState<any>(null); const [err, setErr] = useState(''); const [meta, setMeta] = useState<any>({})
  const load = () => { api(`/api/notifications?limit=100${cat ? `&category=${cat}` : ''}${unreadOnly ? '&unread_only=true' : ''}`).then(d => { setItems(d.items); setMeta(d) }).catch(e => setErr(e.message)); api('/api/notifications/preferences').then(setPrefs).catch(() => {}) }
  useEffect(() => { load() }, [cat, unreadOnly])
  const savePrefs = async (patch: any) => { try { setPrefs(await api('/api/notifications/preferences', { method: 'PUT', body: JSON.stringify(patch) })); toast('Preferences saved') } catch (e: any) { toast(e.message, true) } }
  const beep = () => { try { const ctx = new AudioContext(); const o = ctx.createOscillator(); o.frequency.value = 880; o.connect(ctx.destination); o.start(); setTimeout(() => o.stop(), 400) } catch {} }
  return <div className="space-y-4"><H>Notification Centre</H><Err e={err} />
    <Card><H>Preferences & delivery</H>
      <div className="flex flex-wrap gap-4 text-sm">
        <label className="flex gap-2 items-center"><input type="checkbox" checked={prefs?.sound_critical ?? true} onChange={e => savePrefs({ sound_critical: e.target.checked })} /> <Volume2 size={16} /> Sound for CRITICAL</label>
        <label className="flex gap-2 items-center"><input type="checkbox" checked={prefs?.browser_enabled ?? true} onChange={e => savePrefs({ browser_enabled: e.target.checked })} /> Browser notifications</label>
        <label className="flex gap-2 items-center"><input type="checkbox" checked={prefs?.email_enabled ?? false} onChange={e => savePrefs({ email_enabled: e.target.checked })} /> <Mail size={16} /> Email (CRITICAL, needs SMTP env: {prefs?.email_configured ? 'configured' : 'not configured'})</label>
        <Btn tone="ghost" onClick={async () => { if ('Notification' in window) { const p = await Notification.requestPermission(); toast(`Browser permission: ${p}`); if (p === 'granted') new Notification('StockPilot test', { body: 'Browser notifications are permitted.' }) } else toast('Notifications API unavailable', true) }}>Request browser permission</Btn>
        <Btn tone="ghost" onClick={beep}>Test sound</Btn>
      </div>
      <p className="text-xs text-slate-500 mt-2">Duplicate alerts are suppressed per symbol+type+trigger for 4 hours (buy opportunities 20h). Delivery status is shown per alert. Alerts never execute orders.</p>
    </Card>
    <div className="flex flex-wrap gap-2 items-center">
      {['','CRITICAL','HIGH','MEDIUM','LOW'].map(c => <button key={c} onClick={() => setCat(c)} className={`px-3 py-1 rounded-full text-sm ${cat === c ? 'bg-slate-900 text-white dark:bg-white dark:text-black' : 'bg-slate-200 dark:bg-slate-700'}`}>{c || 'All'} </button>)}
      <label className="text-sm flex gap-1 items-center"><input type="checkbox" checked={unreadOnly} onChange={e => setUnreadOnly(e.target.checked)} /> Unread only</label>
      <span className="text-sm text-slate-500">{meta.unread ?? 0} unread · {meta.critical_unread ?? 0} critical unread</span>
      <Btn tone="ghost" onClick={async () => { await api('/api/notifications/read-all', { method: 'POST' }); load() }}>Mark all read</Btn>
    </div>
    {items.length === 0 ? <Card>No notifications in this filter. Run “Evaluate exits” in Sell Alerts or scan the watchlist.</Card> : items.map((n: any) => <Card key={n.id} className={n.read ? 'opacity-70' : 'border-emerald-500'}>
      <div className="flex flex-wrap gap-2 items-center"><Badge className={catColor(n.category)}>{n.category}</Badge><span className="font-bold">{n.symbol || ''} {n.title}</span>{!n.read && <Badge className="bg-emerald-600 text-white">UNREAD</Badge>}<span className="text-xs text-slate-500">{new Date(n.created_at).toLocaleString('en-IN')} · delivery: {n.delivery_status}</span></div>
      <p className="text-sm mt-1">{n.message}</p>
      <p className="text-xs text-slate-500 mt-1">Price {inr(n.price)} · Trigger {inr(n.trigger_level)} · P&L {inr(n.pnl)} · {n.data_freshness}</p>
      <p className="text-sm mt-1"><b>Next:</b> {n.action}</p>
      <div className="mt-2 flex gap-2">{!n.read && <Btn tone="ghost" onClick={async () => { await api(`/api/notifications/${n.id}/read`, { method: 'POST' }); load() }}><Check size={14} /> Mark read</Btn>}</div>
    </Card>)}
  </div>
}

export function ApprovalsView({ toast, go }: any) {
  const [items, setItems] = useState<any[]>([]); const [err, setErr] = useState(''); const [busy, setBusy] = useState<number | null>(null)
  const load = () => api('/api/proposals').then(d => setItems(d.items)).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])
  const act = async (p: any, approve: boolean) => {
    if (approve && !confirm(`Approve PAPER ${p.side} ${p.quantity} × ${p.symbol} at ₹${p.entry_price}? Price/cash/risk will be revalidated. No real order is sent.`)) return
    setBusy(p.id); try {
      if (approve) { const key = crypto.randomUUID(); const r = await api(`/api/proposals/${p.id}/approve`, { method: 'POST', body: JSON.stringify({ idempotency_key: key }) }); toast(`Executed in paper ledger: ${r.transaction.side} ${r.transaction.quantity} × ${r.transaction.symbol}`) }
      else { await api(`/api/proposals/${p.id}/reject`, { method: 'POST' }); toast('Proposal rejected') }
      load()
    } catch (e: any) { toast(e.message, true); load() } finally { setBusy(null) }
  }
  return <div className="space-y-4"><H>Approval Centre</H><Err e={err} /><p className="text-sm text-slate-500">Every order needs explicit approval. Approval revalidates price (material move &gt;1% invalidates), cash, risk and position limits, and checks the proposal still matches. Idempotency keys prevent duplicate execution. <b>No real-money execution endpoint exists in this version.</b></p>
    {items.length === 0 ? <Card>No proposals yet. Create one from a BUY_CANDIDATE stock page (WAIT_FOR_ENTRY proposals are rejected by the server).</Card> : items.map((p: any) => <Card key={p.id}>
      <div className="flex flex-wrap gap-2 items-center"><Badge className={p.status === 'PENDING' ? 'bg-amber-500 text-black' : p.status === 'EXECUTED' ? 'bg-emerald-600 text-white' : 'bg-slate-500 text-white'}>{p.side} · {p.status}</Badge><button className="font-bold underline" onClick={() => go('stock', p.symbol)}>{p.symbol}</button><span className="text-sm">qty {p.quantity} · entry {inr(p.entry_price)} · stop {inr(p.stop_loss)} · target {inr(p.target)}</span><span className="text-xs text-slate-500">expires {new Date(p.expires_at).toLocaleString('en-IN')}</span></div>
      {p.payload?.sizing && <p className="text-sm mt-2">Capital required {inr(p.payload.sizing.capital_required)} · max planned loss {inr(p.payload.sizing.max_planned_loss)} · strategy {p.payload.strategy} · score {p.payload.score}/100 · {p.payload.exchange} · MARKET_PAPER</p>}
      {p.payload?.sizing?.explanation && <details className="text-sm mt-1"><summary className="cursor-pointer">Sizing calculation</summary><ul className="list-disc ml-5">{p.payload.sizing.explanation.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></details>}
      {p.status === 'PENDING' && <div className="flex gap-2 mt-3"><Btn onClick={() => act(p, true)} disabled={busy === p.id}>{busy === p.id ? 'Working…' : 'Approve (paper)'}</Btn><Btn tone="danger" onClick={() => act(p, false)}><X size={14} /> Reject</Btn></div>}
    </Card>)}
  </div>
}

export function HistoryView() {
  const [d, setD] = useState<any>(null); const [err, setErr] = useState('')
  useEffect(() => { api('/api/transactions?limit=200').then(setD).catch(e => setErr(e.message)) }, [])
  return <div className="space-y-3"><H>Trade History (paper ledger)</H><Err e={err} />{!d ? <Loading /> : d.items.length === 0 ? <Card>No transactions yet.</Card> : <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-700">{['Date','Symbol','Side','Qty','Price','Amount','Cost','Realized P&L'].map(h => <th key={h} className="py-2 pr-3">{h}</th>)}</tr></thead><tbody>{d.items.map((t: any) => <tr key={t.id} className="border-b border-slate-100 dark:border-slate-800"><td className="py-2 pr-3">{new Date(t.created_at).toLocaleString('en-IN')}</td><td className="font-semibold">{t.symbol}</td><td>{t.side}</td><td>{t.quantity}</td><td>{inr(t.price)}</td><td>{inr(t.amount)}</td><td>{inr(t.cost)}</td><td className={t.realized_pnl >= 0 ? 'text-emerald-600' : 'text-red-600'}>{inr(t.realized_pnl)}</td></tr>)}</tbody></table></div>}</div>
}

export function BacktestView({ toast }: any) {
  const [sym, setSym] = useState('RELIANCE'); const [cap, setCap] = useState(100000); const [strat, setStrat] = useState(''); const [r, setR] = useState<any>(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  const run = async () => { setBusy(true); setErr(''); try { setR(await api('/api/backtest', { method: 'POST', body: JSON.stringify({ symbol: sym.toUpperCase(), capital: Number(cap), strategy: strat || null }) })) } catch (e: any) { setErr(e.message) } finally { setBusy(false) } }
  const M = ({ m, title }: any) => m ? <Card><H>{title}</H><div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-sm">{[['Trades', m.trades], ['Total return', pct(m.total_return_pct)], ['Benchmark', pct(m.benchmark_return_pct)], ['Win rate', pct(m.win_rate_pct)], ['Profit factor', m.profit_factor ?? '— (no losing trades)'], ['Max drawdown', pct(m.max_drawdown_pct)], ['Avg win', inr(m.avg_win)], ['Avg loss', inr(m.avg_loss)], ['Avg holding (sessions)', m.avg_holding_sessions], ['Costs', inr(m.transaction_costs)]].map(([k, v]: any) => <div key={k}><div className="text-xs text-slate-500">{k}</div><div className="font-semibold">{v}</div></div>)}</div></Card> : null
  return <div className="space-y-4"><H>Backtesting — measured, not claimed</H><Err e={err} />
    <Card><div className="flex flex-wrap gap-3 items-end">
      <label className="text-sm">Symbol<input value={sym} onChange={e => setSym(e.target.value)} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
      <label className="text-sm">Capital ₹<input type="number" value={cap} onChange={e => setCap(Number(e.target.value))} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
      <label className="text-sm">Strategy<select value={strat} onChange={e => setStrat(e.target.value)} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2"><option value="">Both (best)</option><option>BREAKOUT</option><option>PULLBACK</option></select></label>
      <Btn onClick={run} disabled={busy}><FlaskConical size={16} className="inline mr-1" />{busy ? 'Running (no look-ahead)…' : 'Run backtest'}</Btn>
    </div><p className="text-xs text-slate-500 mt-2">Signal at close t → entry at next open · costs {pct(0.1)} + slippage {pct(0.05)} per side · walk-forward split shown separately · runs only on demand (never automatically).</p></Card>
    {r && <><M m={r.metrics} title={`${r.symbol} · ${r.period.from} → ${r.period.to} · source ${r.data_source}`} />{r.walk_forward && <M m={r.walk_forward.second_half_out_of_sample} title={`Out-of-sample second half (split ${r.walk_forward.split_date})`} />}
      <Card><H>Trades ({r.trades.length})</H>{r.trades.length === 0 ? <p className="text-sm">No trades generated. Small/empty samples prove nothing — see limitations.</p> : <div className="overflow-x-auto max-h-96 overflow-y-auto"><table className="w-full text-sm"><thead><tr className="text-left text-slate-500">{['Entry','Exit','Strategy','Entry ₹','Exit ₹','Qty','P&L','Sessions','Reason'].map(h => <th key={h} className="py-1 pr-2">{h}</th>)}</tr></thead><tbody>{r.trades.map((t: any, i: number) => <tr key={i} className="border-t border-slate-100 dark:border-slate-800"><td>{t.entry_date}</td><td>{t.exit_date}</td><td>{t.strategy}</td><td>{num(t.entry_price)}</td><td>{num(t.exit_price)}</td><td>{t.quantity}</td><td className={t.pnl >= 0 ? 'text-emerald-600' : 'text-red-600'}>{inr(t.pnl)}</td><td>{t.holding_sessions}</td><td>{t.exit_reason}</td></tr>)}</tbody></table></div>}</Card>
      <Card><H>Limitations</H><ul className="list-disc ml-5 text-sm">{r.limitations.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></Card></>}
  </div>
}

export function CapitalView({ toast }: any) {
  const [cap, setCap] = useState<any>(null); const [strat, setStrat] = useState<any>({}); const [err, setErr] = useState('')
  useEffect(() => { api('/api/capital').then(d => { setCap(d.capital); setStrat(d.strategy_config) }).catch(e => setErr(e.message)) }, [])
  if (!cap) return <Loading />
  const set = (k: string, v: any) => setCap({ ...cap, [k]: v })
  const field = (label: string, k: string, step = 'any') => <label className="text-sm">{label}<input type="number" step={step} value={cap[k] ?? ''} onChange={e => set(k, e.target.value === '' ? 0 : Number(e.target.value))} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
  const save = async () => { setErr(''); try { const r = await api('/api/capital', { method: 'PUT', body: JSON.stringify({ ...cap, strategy_config: strat }) }); setCap(r.capital); toast('Capital settings saved — all sizing recalculates from these values') } catch (e: any) { setErr(e.message) } }
  return <div className="space-y-4"><H>Capital Settings — start small</H><Err e={err} />
    <Card><p className="text-sm mb-3">Real-money capital at launch: <b>₹0</b>. Default mode is <b>PAPER</b> with a configurable virtual balance. Nothing auto-increases your capital and no trade is forced to a minimum.</p>
      <div className="grid md:grid-cols-3 gap-3">
        {field('Virtual portfolio balance ₹', 'virtual_balance')} {field('Available cash ₹', 'available_cash')} {field('Real-money planning budget ₹ (planning only)', 'real_money_planning_budget')}
        {field('Risk per trade %', 'risk_per_trade_pct', '0.1')} {field('Max per position %', 'max_position_pct', '0.1')} {field('Max sector exposure %', 'max_sector_pct', '0.1')}
        {field('Max portfolio exposure %', 'max_portfolio_exposure_pct', '0.1')} {field('Min cash reserve %', 'min_cash_reserve_pct', '0.1')} {field('Max aggregate open risk %', 'max_aggregate_open_risk_pct', '0.1')}
        {field('Max open positions', 'max_open_positions', '1')} {field('Transaction cost %', 'transaction_cost_pct', '0.01')} {field('Slippage buffer %', 'slippage_pct', '0.01')}
      </div>
      <div className="mt-4"><H>Strategy config</H><div className="grid md:grid-cols-3 gap-3">
        {Object.entries(strat).map(([k, v]: any) => <label key={k} className="text-sm">{k}<input type="number" step="any" value={String(v)} onChange={e => setStrat({ ...strat, [k]: Number(e.target.value) })} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>)}
      </div></div>
      <div className="mt-4"><Btn onClick={save}>Save settings</Btn></div>
    </Card></div>
}

export function RiskView({ toast }: any) {
  const [calc, setCalc] = useState({ capital: 10000, entry_price: 500, stop_loss: 475, risk_pct: 0.5 }); const [out, setOut] = useState<any>(null); const [ks, setKs] = useState<any>(null); const [sys, setSys] = useState<any>(null); const [err, setErr] = useState('')
  useEffect(() => { api('/api/system').then(setSys).catch(() => {}); api('/api/capital').then(d => setKs(d.computed.kill_switch)).catch(() => {}) }, [])
  const runCalc = async () => { try { setOut(await api('/api/calculator/position-size', { method: 'POST', body: JSON.stringify(calc) })) } catch (e: any) { setErr(e.message) } }
  const toggleKs = async () => { if (!confirm(ks?.enabled ? 'Disable kill switch (re-enable recommendations/trading approval)?' : 'ACTIVATE KILL SWITCH? Recommendations and approvals will be blocked.')) return; try { setKs(await api('/api/system/kill-switch', { method: 'POST', body: JSON.stringify({ enabled: !ks?.enabled, reason: 'owner toggle from Risk page' }) })); toast(ks?.enabled ? 'Kill switch off' : 'Kill switch ON — blocked') } catch (e: any) { toast(e.message, true) } }
  return <div className="space-y-4"><H>Risk Management</H><Err e={err} />
    <Card className={ks?.enabled ? 'border-red-500' : ''}><div className="flex flex-wrap gap-3 items-center"><Shield className={ks?.enabled ? 'text-red-500' : 'text-emerald-500'} size={28} /><div><div className="font-bold">{ks?.enabled ? 'KILL SWITCH ACTIVE — recommendations & approvals blocked' : 'Kill switch off'}</div><div className="text-xs text-slate-500">{ks?.reason || ''} {ks?.updated_at || ''}</div></div><Btn tone={ks?.enabled ? 'primary' : 'danger'} onClick={toggleKs}>{ks?.enabled ? 'Disable kill switch' : 'Activate kill switch'}</Btn></div></Card>
    <Card><H><Calculator className="inline mr-2" size={18} />Position-size calculator</H>
      <div className="grid md:grid-cols-4 gap-3">{Object.entries(calc).map(([k, v]: any) => <label key={k} className="text-sm">{k.replaceAll('_', ' ')}<input type="number" step="any" value={v} onChange={e => setCalc({ ...calc, [k]: Number(e.target.value) })} className="block w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>)}</div>
      <div className="mt-3"><Btn onClick={runCalc}>Calculate</Btn></div>
      {out && <div className="mt-3 text-sm">{out.valid ? <p>Quantity <b>{out.quantity}</b> · capital required <b>{inr(out.capital_required)}</b> · maximum planned loss <b>{inr(out.max_planned_loss)}</b></p> : <p className="text-red-500 font-medium">{out.reason}</p>}<ul className="list-disc ml-5 mt-2">{(out.explanation || []).map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></div>}
    </Card>
    <Card><H>Exit rules in force</H><p className="text-sm">Initial stop: ATR-based (default 2×ATR, floored by swing/support structure; rejected if distance &gt; configured max %). Target: 2R default. Partial profit at 1R default. Trailing: EMA20/ATR after 1R, never moves down. Time exit review at 10–15 sessions with &lt;0.5R progress; max holding configurable in Capital → Strategy config. All rules are in Capital settings and are backtestable.</p></Card>
    {sys && <Card><H><HeartPulse className="inline mr-2" size={18} />System health (lightweight)</H><div className="grid md:grid-cols-4 gap-2 text-sm"><div><div className="text-xs text-slate-500">Resource mode</div><b>{sys.resource_mode}</b></div><div><div className="text-xs text-slate-500">Avg latency</div><b>{sys.avg_latency_ms} ms</b></div><div><div className="text-xs text-slate-500">Cache hit rate</div><b>{sys.cache?.hit_rate ?? 0}%</b></div><div><div className="text-xs text-slate-500">Active background tasks</div><b>{sys.active_tasks}</b></div><div><div className="text-xs text-slate-500">Memory</div><b>{sys.memory?.rss_mb ? `${sys.memory.rss_mb} MB RSS` : 'psutil not installed'}</b></div><div><div className="text-xs text-slate-500">Last provider update</div><b className="break-all">{sys.last_provider_update || '—'}</b></div></div></Card>}
  </div>
}

export function MarketView() {
  const [d, setD] = useState<any>(null); const [err, setErr] = useState(''); const [testRes, setTestRes] = useState<any>(null); const [testing, setTesting] = useState(false)
  useEffect(() => { api('/api/settings/market-data').then(setD).catch(e => setErr(e.message)) }, [])
  const testConn = async () => { setTesting(true); setTestRes(null); setErr(''); try { setTestRes(await api('/api/settings/market-data/test?symbol=RELIANCE', { method: 'POST' })) } catch (e: any) { setErr(e.message) } finally { setTesting(false) } }
  if (!d) return <Loading />
  return <div className="space-y-4"><H>Market Data Settings</H><Err e={err} />
    <Card><div className="grid md:grid-cols-2 gap-3 text-sm">
      <div><div className="text-xs text-slate-500">Active provider</div><b>{d.name}</b> ({d.source})</div><div><div className="text-xs text-slate-500">Mode</div><b>{d.mode}</b></div>
      <div><div className="text-xs text-slate-500">Delay / freshness note</div><b>{d.delay_note}</b></div><div><div className="text-xs text-slate-500">Universe configured</div><b>{d.universe_size} symbols</b> (liquid NSE list — not every listing)</div>
      <div><div className="text-xs text-slate-500">Resource mode</div><b>{d.resource_mode}</b> · bars {d.max_bars} · concurrency {d.concurrency}</div><div><div className="text-xs text-slate-500">Last updated (provider date)</div><b>{d.last_updated}</b></div>
    </div>
      <p className="text-sm mt-3">{d.note}</p>
      <p className="text-sm mt-2">To go live: choose a legitimate provider you have rights to use (e.g. EODHD, Twelve Data, Alpha Vantage, or an exchange-authorised vendor — check pricing, redistribution terms, rate limits and delayed vs real-time entitlement), implement/expose its <code>/history</code> and <code>/quote</code> endpoints per <code>docs/PROVIDERS.md</code>, then set <code>MARKET_PROVIDER=http</code>, <code>MARKET_PROVIDER_BASE_URL</code>, <code>MARKET_PROVIDER_API_KEY</code>. Unofficial scraping is intentionally not used as the production foundation. If the provider fails, the app shows <b>DATA UNAVAILABLE</b> — demo data is never silently substituted for live.</p>
      <div className="mt-3 flex flex-wrap gap-3 items-center"><Btn onClick={testConn} disabled={testing}>{testing ? 'Testing provider…' : 'Test provider connection (RELIANCE)'}</Btn>
      {testRes && <span className="text-sm">OK: {testRes.symbol} ₹{testRes.price} · prev ₹{testRes.prev_close} · source {testRes.source} · {testRes.delay_note} · ts {testRes.timestamp}</span>}</div>
    </Card></div>
}

export function PasswordForm({ toast }: any) {
  const [cur, setCur] = useState(''); const [nw, setNw] = useState(''); const [cf, setCf] = useState(''); const [err, setErr] = useState('')
  const save = async () => { setErr(''); if (nw !== cf) { setErr('New passwords do not match'); return } try { await api('/api/auth/change-password', { method: 'POST', body: JSON.stringify({ current_password: cur, new_password: nw }) }); setCur(''); setNw(''); setCf(''); toast('Password changed — other sessions signed out') } catch (e: any) { setErr(e.message) } }
  return <div><Err e={err} /><div className="flex flex-wrap gap-2 items-end">
    <label className="text-sm">Current password<input type="password" value={cur} onChange={e => setCur(e.target.value)} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
    <label className="text-sm">New password (min 10)<input type="password" value={nw} onChange={e => setNw(e.target.value)} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
    <label className="text-sm">Confirm<input type="password" value={cf} onChange={e => setCf(e.target.value)} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label>
    <Btn onClick={save}>Change password</Btn></div></div>
}

export function SecurityView({ user, toast }: any) {
  const [prefs, setPrefs] = useState<any>(null); const [st, setSt] = useState<any>(null)
  const [mfa, setMfa] = useState<any>(null); const [setupData, setSetupData] = useState<any>(null); const [code, setCode] = useState(''); const [backups, setBackups] = useState<string[]>([]); const [disPw, setDisPw] = useState(''); const [disCode, setDisCode] = useState(''); const [mfaErr, setMfaErr] = useState('')
  const loadMfa = () => api('/api/auth/mfa/status').then(setMfa).catch(() => {})
  useEffect(() => { api('/api/notifications/preferences').then(setPrefs).catch(() => {}); api('/api/auth/status').then(setSt).catch(() => {}); loadMfa() }, [])
  const setup = async () => { setMfaErr(''); try { setSetupData(await api('/api/auth/mfa/setup', { method: 'POST' })) } catch (e: any) { setMfaErr(e.message) } }
  const enable = async () => { setMfaErr(''); try { const r = await api('/api/auth/mfa/enable', { method: 'POST', body: JSON.stringify({ code }) }); setBackups(r.backup_codes || []); setSetupData(null); setCode(''); loadMfa(); toast('MFA enabled — save your backup codes now') } catch (e: any) { setMfaErr(e.message) } }
  const disable = async () => { setMfaErr(''); try { await api('/api/auth/mfa/disable', { method: 'POST', body: JSON.stringify({ password: disPw, code: disCode }) }); setDisPw(''); setDisCode(''); loadMfa(); toast('MFA disabled') } catch (e: any) { setMfaErr(e.message) } }
  return <div className="space-y-4"><H>Security Settings</H>
    <Card><div className="text-sm space-y-1"><p><b>Signed in:</b> {user?.email}</p><p><b>Password:</b> Argon2id hashed server-side · min 10 chars · session cookie HttpOnly + SameSite=Lax (Secure in production via <code>COOKIE_SECURE=true</code>)</p><p><b>CSRF:</b> double-submit token required on all mutations · <b>Rate limit:</b> 5 login attempts/min/IP · <b>Registration:</b> {st?.registration_open ? 'open (no owner yet / env enabled)' : 'disabled — owner-only (set ALLOW_REGISTRATION=true only intentionally)'}</p><p><b>Authorisation:</b> server-side on every endpoint · <b>Audit log:</b> logins, settings, proposals, executions, kill-switch recorded in DB</p><p><b>MFA (TOTP):</b> {mfa?.mfa_enabled ? 'enabled' : 'not enabled'} · Front-end bundles contain no secrets; all keys are server env vars.</p></div></Card>
    <Card><H>Two-factor authentication (TOTP)</H><Err e={mfaErr} />
      {mfa?.mfa_enabled ? <div className="text-sm space-y-2"><p className="text-emerald-600 font-medium">MFA enabled · {mfa.backup_codes_remaining} backup codes remaining. To disable, enter your password + a current authenticator/backup code:</p>
        <div className="flex flex-wrap gap-2 items-end"><label className="text-sm">Password<input type="password" value={disPw} onChange={e => setDisPw(e.target.value)} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label><label className="text-sm">Code<input value={disCode} onChange={e => setDisCode(e.target.value)} placeholder="123456 or XXXX-XXXX" className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label><Btn tone="danger" onClick={disable}>Disable MFA</Btn></div></div>
      : setupData ? <div className="text-sm space-y-2"><p>Add this secret in your authenticator app (Google Authenticator / Authy / 1Password / KeePass), or use the otpauth URL:</p>
        <div className="font-mono break-all rounded-lg bg-slate-100 dark:bg-slate-800 p-3">Secret: {setupData.secret}</div>
        <div className="font-mono break-all rounded-lg bg-slate-100 dark:bg-slate-800 p-3">{setupData.otpauth_url}</div>
        <div className="flex flex-wrap gap-2 items-end"><label className="text-sm">6-digit code from app<input value={code} onChange={e => setCode(e.target.value)} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label><Btn onClick={enable}>Enable MFA</Btn></div></div>
      : <div className="text-sm space-y-2"><p>Strongly recommended before any non-local deployment. Works with any standard TOTP authenticator app. Your secret is encrypted at rest on the server and never shown again after setup.</p><Btn onClick={setup}>Start MFA setup</Btn></div>}
      {backups.length > 0 && <div className="mt-3 rounded-lg bg-amber-100 dark:bg-amber-950 p-3 text-sm"><b>Backup codes — shown once, store offline now:</b><div className="font-mono mt-1">{backups.join('  ·  ')}</div></div>}
    </Card>
    <Card><H>Change password</H><PasswordForm toast={toast} /></Card>
    <Card><H>Notification security prefs</H>{prefs ? <label className="text-sm flex gap-2 items-center"><input type="checkbox" checked={!!prefs.email_enabled} onChange={async e => { setPrefs(await api('/api/notifications/preferences', { method: 'PUT', body: JSON.stringify({ email_enabled: e.target.checked }) })); toast('Saved') }} /> Email CRITICAL alerts (SMTP configured on server: {prefs.email_configured ? 'yes' : 'no'})</label> : <Loading />}</Card>
  </div>
}

export function AiView({ toast }: any) {
  const [sym, setSym] = useState('SUNPHARMA'); const [out, setOut] = useState<any>(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState('')
  const run = async (withAlert = false) => { setBusy(true); setErr(''); try { setOut(await api('/api/ai/explain', { method: 'POST', body: JSON.stringify({ symbol: sym.toUpperCase(), alert_type: withAlert ? 'EXIT_EVAL' : undefined }) })) } catch (e: any) { setErr(e.message) } finally { setBusy(false) } }
  const e = out?.explanation
  return <div className="space-y-4"><H>AI Explanation Assistant</H><Err e={err} />
    <Card><p className="text-sm">AI explains <b>structured quantitative output only</b> (score breakdown, strategy conditions, sizing). It cannot change signals, override risk, approve or execute trades, and cannot invent prices. With no <code>AI_API_KEY</code> configured, a deterministic template explains the same structured data — the engine keeps working.</p>
      <div className="flex flex-wrap gap-3 items-end mt-3"><label className="text-sm">Symbol<input value={sym} onChange={e => setSym(e.target.value)} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" /></label><Btn onClick={() => run(false)} disabled={busy}>{busy ? 'Explaining…' : 'Explain selection / delay'}</Btn><Btn tone="ghost" onClick={() => run(true)} disabled={busy}>Explain exit alerts (if any)</Btn></div></Card>
    {e && <Card><div className="text-xs text-slate-500">Provider: {e.provider} · Score {out.structured?.score}/100 · Status {out.structured?.evaluation?.status}</div><p className="mt-2">{e.summary}</p><H>Why selected</H><ul className="list-disc ml-5 text-sm">{(e.why_selected || []).map((x: string, i: number) => <li key={i}>{x}</li>)}</ul><H className="mt-3">Why delayed / caution</H><p className="text-sm">{e.why_delayed}</p><H className="mt-3">Capital</H><p className="text-sm">{e.capital_explanation}</p><H className="mt-3">Risks</H><ul className="list-disc ml-5 text-sm">{(e.risks || []).map((x: string, i: number) => <li key={i}>{x}</li>)}</ul><H className="mt-3">Invalidation</H><ul className="list-disc ml-5 text-sm">{(e.invalidation || []).map((x: string, i: number) => <li key={i}>{x}</li>)}</ul><p className="text-sm mt-3"><b>Next action:</b> {e.next_action}</p></Card>}
  </div>
}

export function ExplorerView({ go }: any) {
  const [q, setQ] = useState(''); const [deb, setDeb] = useState(''); const [items, setItems] = useState<any[]>([]); const [err, setErr] = useState('')
  useEffect(() => { const t = setTimeout(() => setDeb(q), 300); return () => clearTimeout(t) }, [q])
  useEffect(() => { api(`/api/universe?limit=100&q=${encodeURIComponent(deb)}`).then(d => setItems(d.items)).catch(e => setErr(e.message)) }, [deb])
  return <div className="space-y-3"><H>Stock Explorer — configured universe</H><Err e={err} />
    <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search symbol or company (debounced)…" className="w-full md:w-96 rounded-lg border border-slate-300 dark:border-slate-600 bg-transparent px-3 py-2" />
    <div className="grid md:grid-cols-3 gap-2">{items.map(s => <button key={s.symbol} onClick={() => go('stock', s.symbol)} className="text-left rounded-xl border border-slate-200 dark:border-slate-700 p-3 hover:border-emerald-500"><div className="font-bold">{s.symbol}</div><div className="text-sm text-slate-500">{s.name}</div><div className="text-xs">{s.exchange} · {s.sector}</div></button>)}</div>
    {items.length === 0 && <Card>No matches.</Card>}
  </div>
}
