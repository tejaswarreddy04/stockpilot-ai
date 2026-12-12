"""Backtesting with no look-ahead: signal evaluated on bars[0..t] at close t,
entry at next bar open, exits evaluated on subsequent bars. Costs + slippage applied.
Walk-forward: report first-half (in-sample window definition) and second-half (out-of-sample) separately.
"""
from __future__ import annotations
from .engine import analyze, evaluate_strategies, compute_sizing, DEFAULT_STRATEGY_CONFIG
from .domain import Bar
import statistics

def _metrics(trades, benchmark_return_pct, total_cost):
    if not trades:
        return {"trades":0,"total_return_pct":0.0,"win_rate_pct":0.0,"profit_factor":0.0,"max_drawdown_pct":0.0,"avg_win":0.0,"avg_loss":0.0,"avg_holding_sessions":0.0,"benchmark_return_pct":round(benchmark_return_pct,2),"transaction_costs":round(total_cost,2),"risk_adjusted_note":"Sharpe-like returns/day not annualised from sparse trades; see limitations."}
    pnls=[t["pnl"] for t in trades]; wins=[p for p in pnls if p>0]; losses=[p for p in pnls if p<=0]
    pf=round(sum(wins)/abs(sum(losses)),2) if losses and sum(losses)!=0 else None
    # equity curve drawdown on trade pnls with starting capital from first trade capital base stored in trades meta
    capital=trades[0].get("capital_base",10000.0)
    eq=capital; peak=capital; maxdd=0.0
    for p in pnls:
        eq+=p; peak=max(peak,eq); dd=(peak-eq)/peak*100 if peak else 0; maxdd=max(maxdd,dd)
    return {"trades":len(trades),"total_return_pct":round(sum(pnls)/capital*100,2),"win_rate_pct":round(len(wins)/len(trades)*100,1),
            "profit_factor":(round(pf,2) if pf is not None else None),"max_drawdown_pct":round(maxdd,2),"avg_win":round(statistics.mean(wins),2) if wins else 0.0,
            "avg_loss":round(statistics.mean(losses),2) if losses else 0.0,"avg_holding_sessions":round(statistics.mean(t["holding_sessions"] for t in trades),1),
            "benchmark_return_pct":round(benchmark_return_pct,2),"transaction_costs":round(total_cost,2),"risk_adjusted_note":"See methodology: risk-adjusted = total_return/max_drawdown shown in UI; sparse samples are unreliable."}

def run_backtest(symbol, bars, benchmark_bars=None, capital=100000.0, strategy_filter=None, config=None, cost_pct=0.10, slippage_pct=0.05):
    cfg={**DEFAULT_STRATEGY_CONFIG, **(config or {})}
    trades=[]; total_cost=0.0
    bench_by_date={b.date:b.close for b in (benchmark_bars or [])}
    i=210  # need SMA200 history before first signal point (available at t, not future)
    open_trade=None
    while i < len(bars)-1:
        bar=bars[i]
        if open_trade is None:
            window=bars[:i+1]
            bench_window=[b for b in (benchmark_bars or []) if b.date<=bar.date]
            if len(window)>=210:
                analysis=analyze(symbol, window, bench_window[-400:] if bench_window else None, None)
                ev=evaluate_strategies(symbol, window, analysis, cfg)
                strat=ev.get("strategy")
                if ev.get("status")=="BUY_CANDIDATE" and (not strategy_filter or strategy_filter==strat):
                    nxt=bars[i+1]
                    entry=nxt.open*(1+slippage_pct/100)
                    stop=ev["stop_loss"]; target=ev["target"]
                    # recompute stop/target distance from actual entry preserving risk distance
                    risk_dist=ev["risk_per_share"] or (entry*0.03)
                    stop=entry-risk_dist; target=entry+risk_dist*float(cfg.get("targetRR",2.0))
                    sizing=compute_sizing(equity=capital, available_cash=capital, entry_price=entry, stop_loss=stop,
                                          risk_pct=0.5, cost_pct=cost_pct, slippage_pct=0.0)
                    qty=sizing["quantity"] if sizing["valid"] else 0
                    if qty>=1:
                        cost=entry*qty*cost_pct/100
                        total_cost+=cost
                        open_trade={"entry_index":i+1,"entry_date":nxt.date.isoformat(),"entry_price":entry,"stop":stop,"target":target,"qty":qty,"capital_base":capital,"cost_in":cost,"strategy":strat}
            i+=1; continue
        else:
            # evaluate exits on bar i (we entered at i since entry_index==i at loop time after increment handling below)
            # Simpler state machine: check current bar after entry bar
            if i>open_trade["entry_index"]:
                price=bar.close
                exit_reason=None; exit_price=None
                trailing=open_trade.get("trailing", open_trade["stop"])
                # trailing update using ATR up to i (no future)
                window=bars[:i+1]
                a=analyze(symbol, window, None, None)
                pos={"entry_price":open_trade["entry_price"],"stop_loss":open_trade["stop"],"target":open_trade["target"],"trailing_stop":trailing,"sessions_held":i-open_trade["entry_index"]}
                from .engine import updated_trailing
                trailing=updated_trailing(pos, window, a, cfg); open_trade["trailing"]=trailing
                if bar.low<=open_trade["stop"]:
                    exit_reason="STOP_LOSS"; exit_price=open_trade["stop"]*(1-slippage_pct/100)
                elif trailing and bar.low<=trailing and bar.close<open_trade["target"]:
                    # conservative: trailing checked on close basis in live engine; in backtest use low breach after entry
                    if bar.close<=trailing:
                        exit_reason="TRAILING_STOP"; exit_price=trailing*(1-slippage_pct/100)
                if exit_price is None and bar.high>=open_trade["target"]:
                    exit_reason="TARGET"; exit_price=open_trade["target"]*(1-slippage_pct/100)
                if exit_price is None and (i-open_trade["entry_index"])>=int(cfg["maxHoldingSessions"]):
                    exit_reason="TIME_EXIT"; exit_price=bar.close*(1-slippage_pct/100)
                if exit_price is None and (i-open_trade["entry_index"])>=15:
                    # time-progress rule: <0.5R after 15 sessions
                    risk=open_trade["entry_price"]-open_trade["stop"]
                    if risk>0 and (bar.close-open_trade["entry_price"])/risk<0.5:
                        exit_reason="TIME_NO_PROGRESS"; exit_price=bar.close*(1-slippage_pct/100)
                if exit_price is not None:
                    gross=(exit_price-open_trade["entry_price"])*open_trade["qty"]
                    cost_out=exit_price*open_trade["qty"]*cost_pct/100
                    total_cost+=cost_out
                    pnl=gross-open_trade["cost_in"]-cost_out
                    trades.append({"symbol":symbol,"strategy":open_trade["strategy"],"entry_date":open_trade["entry_date"],"exit_date":bar.date.isoformat(),
                                   "entry_price":round(open_trade["entry_price"],2),"exit_price":round(exit_price,2),"quantity":open_trade["qty"],
                                   "pnl":round(pnl,2),"holding_sessions":i-open_trade["entry_index"],"exit_reason":exit_reason,"capital_base":capital,"costs":round(open_trade["cost_in"]+cost_out,2)})
                    open_trade=None
            i+=1
    if open_trade is not None:
        price=bars[-1].close*(1-slippage_pct/100); gross=(price-open_trade["entry_price"])*open_trade["qty"]
        cost_out=price*open_trade["qty"]*cost_pct/100; total_cost+=cost_out
        trades.append({"symbol":symbol,"strategy":open_trade["strategy"],"entry_date":open_trade["entry_date"],"exit_date":bars[-1].date.isoformat(),
                       "entry_price":round(open_trade["entry_price"],2),"exit_price":round(price,2),"quantity":open_trade["qty"],
                       "pnl":round(gross-open_trade["cost_in"]-cost_out,2),"holding_sessions":len(bars)-1-open_trade["entry_index"],"exit_reason":"END_OF_DATA","capital_base":capital,"costs":round(open_trade["cost_in"]+cost_out,2)})
    bench_ret=0.0
    if benchmark_bars and len(benchmark_bars)>=2:
        bench_ret=(benchmark_bars[-1].close/benchmark_bars[0].close-1)*100
    metrics=_metrics(trades, bench_ret, total_cost)
    # split by date half for walk-forward honesty
    mid=bars[len(bars)//2].date if bars else None
    first=[t for t in trades if t["entry_date"]<=mid.isoformat()] if mid else []
    second=[t for t in trades if t["entry_date"]>mid.isoformat()] if mid else []
    def bench_between(a,b):
        if not benchmark_bars: return 0.0
        aa=[x for x in benchmark_bars if x.date>=a]; bb=[x for x in benchmark_bars if x.date<=b]
        if aa and bb: return (bb[-1].close/aa[0].close-1)*100
        return 0.0
    walk={}
    if mid and bars:
        walk={"first_half":_metrics(first, bench_between(bars[0].date,mid),sum(t.get("costs",0) for t in first)),"second_half_out_of_sample":_metrics(second, bench_between(mid,bars[-1].date),sum(t.get("costs",0) for t in second)),
              "split_date":mid.isoformat(),"note":"Second half is untouched by any parameter fitting in this tool (no fitting is performed). Small samples are unreliable."}
    regimes={}
    if benchmark_bars:
        # crude regime by benchmark SMA200 at entry (computed from bench series passed)
        pass
    limitations=[]
    if bars and bars[0].source if False else False: pass
    limitations.append("Signals use only bars up to signal date; entry at next open (no look-ahead).")
    limitations.append("Universe/survivorship: demo provider covers a present-day curated list only; historical constituents are not reconstructed — survivorship bias remains in demo mode.")
    limitations.append(f"Sample: {len(trades)} trades. Do not claim profitability from small/cherry-picked samples.")
    limitations.append("Corporate actions, dividends, taxes and intraday path are approximated; gap-through-stop risk is modelled only via next-open/stop slippage.")
    return {"symbol":symbol,"metrics":metrics,"trades":trades,"walk_forward":walk,"limitations":limitations,
            "period":{"from":bars[0].date.isoformat() if bars else None,"to":bars[-1].date.isoformat() if bars else None,"bars":len(bars)},
            "assumptions":{"capital":capital,"cost_pct":cost_pct,"slippage_pct":slippage_pct,"strategy":strategy_filter,"config":cfg}}
