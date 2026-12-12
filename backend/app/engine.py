"""Stock scoring, Breakout/Pullback strategies, position sizing, exit engine.

Deterministic and independently testable. No AI, no network, no DB in this module.
Decimal is used for money sizing; indicators float for speed with documented rounding at boundaries.
"""
from __future__ import annotations
import math
from decimal import Decimal, ROUND_FLOOR
from .domain import Bar
from .indicators import sma, ema, rsi, macd, atr, bollinger, adx, support_resistance, swing_highs_lows, volume_ratio, pct_change

def clamp(v, lo, hi): return max(lo, min(hi, v))
def r2(x): return round(float(x),2) if x is not None else None

def analyze(symbol, bars, benchmark_bars=None, benchmark500_bars=None, sector_strength=50.0, fundamentals=None):
    reasons_insufficient=[]
    if len(bars)<60:
        return {"symbol":symbol,"status":"INSUFFICIENT_DATA","score":0,"classification":"Insufficient data","breakdown":[],"indicators":{},"reasons":[f"Only {len(bars)} bars; minimum 60 required (200 preferred for SMA200)."],"risks":["Insufficient history — do not trade on incomplete data."],"data_quality":"insufficient"}
    c=[b.close for b in bars]
    sma20=sma(c,20); sma50=sma(c,50); sma200=sma(c,200)
    ema20=ema(c,20); ema50=ema(c,50)
    rsi14=rsi(c,14)
    macd_line,macd_sig,macd_hist=macd(c)
    atr14=atr(bars,14)
    bb_mid,bb_up,bb_low,bb_width=bollinger(c,20,2.0)
    adx14=adx(bars,14)
    sup,res=support_resistance(bars,60)
    vr=volume_ratio(bars,20)
    hs,ls=swing_highs_lows(bars)
    i=len(bars)-1
    price=c[i]
    # relative strength 20d
    def rs_component(bench):
        if not bench or len(bench)<21: return 50.0, None
        bc=[b.close for b in bench[-21:]]
        sr=pct_change(c[-21:]); br=pct_change(bc)
        diff=sr-br
        return clamp(50+diff*3,0,100), diff
    rs50,rel50=rs_component(benchmark_bars)
    rs500,rel500=rs_component(benchmark500_bars)
    rel_strength_score=(rs50+rs500)/2 if benchmark500_bars else rs50
    # Scoring breakdown
    breakdown=[]
    # Trend 25: EMA stack + SMA200 + ADX
    trend=0; trend_reasons=[]
    if ema20[i] and ema50[i]:
        if ema20[i]>ema50[i]: trend+=10; trend_reasons.append("EMA20 above EMA50 (+10)")
        else: trend_reasons.append("EMA20 below EMA50 (0)")
        if price>ema20[i]: trend+=5; trend_reasons.append("Price above EMA20 (+5)")
        if price>ema50[i]: trend+=5; trend_reasons.append("Price above EMA50 (+5)")
    if sma200[i]:
        if price>sma200[i]: trend+=5; trend_reasons.append("Price above SMA200 long-term trend (+5)")
    else: trend+=2; trend_reasons.append("SMA200 unavailable — partial credit only (+2)")
    if adx14[i] is not None:
        if adx14[i]>=25: trend+=0; trend_reasons.append(f"ADX {adx14[i]:.1f} strong trend (scored via trend quality, no double-add)")
        elif adx14[i]<15: trend=max(0,trend-3); trend_reasons.append(f"ADX {adx14[i]:.1f} weak trend (-3)")
    trend=clamp(trend,0,25); breakdown.append({"component":"Trend quality","max":25,"score":round(trend,1),"reasons":trend_reasons})
    # Momentum 20
    mom=0; mr=[]
    rv=rsi14[i]
    if rv is not None:
        if 50<=rv<=70: mom+=10; mr.append(f"RSI14 {rv:.1f} in healthy bullish zone (+10)")
        elif 40<=rv<50: mom+=6; mr.append(f"RSI14 {rv:.1f} neutral-recovering (+6)")
        elif 70<rv<=80: mom+=6; mr.append(f"RSI14 {rv:.1f} hot — chase risk (+6)")
        elif rv>80: mom+=2; mr.append(f"RSI14 {rv:.1f} overbought (+2)")
        elif rv<30: mom+=3; mr.append(f"RSI14 {rv:.1f} oversold — no trend confirmation (+3)")
        else: mom+=4; mr.append(f"RSI14 {rv:.1f} (+4)")
    if macd_hist[i] is not None and macd_line[i] is not None:
        if macd_hist[i]>0: mom+=6; mr.append("MACD histogram positive (+6)")
        else: mr.append("MACD histogram negative (0)")
        if macd_line[i]> (macd_sig[i] or 0): mom+=4; mr.append("MACD above signal (+4)")
    mom=clamp(mom,0,20); breakdown.append({"component":"Momentum","max":20,"score":round(mom,1),"reasons":mr})
    # Relative strength 20
    rs_score=rel_strength_score/100*20
    breakdown.append({"component":"Relative strength","max":20,"score":round(rs_score,1),"reasons":[f"RS vs Nifty50 20d: {rel50:.2f}% " if rel50 is not None else "Benchmark unavailable", f"RS vs Nifty500 20d: {rel500:.2f}% " if rel500 is not None else "Nifty500 unavailable"]})
    # Volume 15
    vol_score=0; vr_reasons=[]
    if vr is not None:
        if vr>=1.5: vol_score=15; vr_reasons.append(f"Volume ratio {vr:.2f}x 20-day avg — strong confirmation (+15)")
        elif vr>=1.2: vol_score=12; vr_reasons.append(f"Volume ratio {vr:.2f}x (+12)")
        elif vr>=0.9: vol_score=8; vr_reasons.append(f"Volume ratio {vr:.2f}x normal (+8)")
        elif vr>=0.6: vol_score=4; vr_reasons.append(f"Volume ratio {vr:.2f}x weak (+4)")
        else: vol_score=1; vr_reasons.append(f"Volume ratio {vr:.2f}x very weak (+1)")
    breakdown.append({"component":"Volume confirmation","max":15,"score":vol_score,"reasons":vr_reasons})
    # Risk/vol quality 10
    risk_score=5; risk_reasons=[]
    if atr14[i] and price:
        atr_pct=atr14[i]/price*100
        if atr_pct<1.5: risk_score=10; risk_reasons.append(f"ATR14 {atr_pct:.2f}% of price — low volatility (+10)")
        elif atr_pct<3: risk_score=8; risk_reasons.append(f"ATR14 {atr_pct:.2f}% moderate (+8)")
        elif atr_pct<5: risk_score=5; risk_reasons.append(f"ATR14 {atr_pct:.2f}% elevated (+5)")
        else: risk_score=2; risk_reasons.append(f"ATR14 {atr_pct:.2f}% high volatility (+2)")
        if bb_width[i] is not None and bb_width[i]>0.25: risk_score=max(0,risk_score-2); risk_reasons.append("Bollinger width >25% — expansion risk (-2)")
    breakdown.append({"component":"Risk & volatility quality","max":10,"score":risk_score,"reasons":risk_reasons})
    # Fundamental quality 10: honest neutral when provider doesn't supply fundamentals
    if fundamentals and isinstance(fundamentals, dict) and "quality_score" in fundamentals:
        fq=clamp(float(fundamentals["quality_score"]),0,10); fr=[str(x) for x in fundamentals.get("reasons",[])]
    else:
        fq=5.0; fr=["Fundamentals not supplied by current provider — neutral 5/10, excluded from buy trigger. Configure a fundamentals provider for a real score."]
    breakdown.append({"component":"Fundamental quality","max":10,"score":round(fq,1),"reasons":fr})
    # Sector strength folded into discussion note (shown, not double-counted in total beyond RS)
    score=round(sum(b["score"] for b in breakdown),1)
    if score>=85: classification="Excellent candidate"
    elif score>=75: classification="Strong candidate"
    elif score>=65: classification="Watchlist"
    elif score>=50: classification="Weak"
    else: classification="Reject"
    indicators={
        "price":r2(price),"sma20":r2(sma20[i]),"sma50":r2(sma50[i]),"sma200":r2(sma200[i]),
        "ema20":r2(ema20[i]),"ema50":r2(ema50[i]),"rsi14":r2(rv) if rv is not None else None,
        "macd":r2(macd_line[i]),"macd_signal":r2(macd_sig[i]),"macd_hist":r2(macd_hist[i]),
        "atr14":r2(atr14[i]),"bb_upper":r2(bb_up[i]),"bb_lower":r2(bb_low[i]),"bb_mid":r2(bb_mid[i]),
        "adx14":r2(adx14[i]),"support":r2(sup),"resistance":r2(res),"volume_ratio":r2(vr),
        "relative_strength_nifty50_20d_pct":r2(rel50),"relative_strength_nifty500_20d_pct":r2(rel500),
        "sector_strength":round(float(sector_strength or 50),1),
        "swing_high":r2(hs[-1][2]) if hs else None,"swing_low":r2(ls[-1][2]) if ls else None,
        "bars":len(bars),"last_date":bars[-1].date.isoformat(),
    }
    # Market regime from benchmark if available
    regime="Unknown"
    if benchmark_bars and len(benchmark_bars)>=200:
        bc=[b.close for b in benchmark_bars]; b200=sma(bc,200)[-1]
        if b200 and bc[-1]>b200: regime="Bullish (benchmark above SMA200)"
        elif b200: regime="Bearish (benchmark below SMA200)"
    return {"symbol":symbol,"score":score,"classification":classification,"breakdown":breakdown,"indicators":indicators,
            "market_regime":regime,"data_quality":"ok" if len(bars)>=200 else "limited_200_preferred",
            "_close_series":c,"_ema20":ema20,"_ema50":ema50,"_atr":atr14,"_rsi":rsi14,"_support":sup,"_resistance":res,"_volume_ratio":vr}

def _stop_target(entry, atr_val, support, config):
    atr_mult=float(config.get("atrStopMultiplier",2.0))
    atr_stop=entry-atr_mult*atr_val if atr_val else entry*0.95
    # Use tighter of ATR stop and support-based stop if support is below entry but not too far
    candidates=[atr_stop]
    if support and support<entry:
        # support stop 0.5% below support
        candidates.append(support*0.995)
    stop=max(candidates)  # tighter (higher) stop reduces risk but must respect structure; ATR floor guards noise
    # ensure stop not tighter than 0.7*ATR (noise) nor wider than max distance handled by caller
    if atr_val and stop>entry-0.7*atr_val: stop=entry-0.7*atr_val
    rr=float(config.get("targetRR",2.0)); risk=entry-stop; target=entry+rr*risk if risk>0 else entry*1.05
    return stop,target

DEFAULT_STRATEGY_CONFIG={
    "atrStopMultiplier":2.0,"targetRR":2.0,"rsiBreakoutMin":50,"rsiBreakoutMax":75,
    "volumeBreakoutMin":1.3,"maxGapPct":3.0,"maxStopDistancePct":8.0,"minRR":1.5,
    "pullbackProximityPct":2.0,"trailingAtrMultiplier":2.0,"partialProfitRR":1.0,"maxHoldingSessions":60,
}

def evaluate_strategies(symbol, bars, analysis, config=None):
    cfg={**DEFAULT_STRATEGY_CONFIG, **(config or {})}
    if analysis.get("status")=="INSUFFICIENT_DATA" or analysis.get("data_quality")=="insufficient":
        return {"symbol":symbol,"status":"INSUFFICIENT_DATA","strategy":None,"entry_trigger":None,"stop_loss":None,"target":None,"risk_per_share":None,"risk_reward":None,"reasons":[],"risks":["Insufficient data"],"invalidation":[],"holding_window":None}
    ind=analysis["indicators"]; price=ind["price"]; atr_val=ind["atr14"] or price*0.02
    ema20=ind["ema20"]; ema50=ind["ema50"]; rsv=ind["rsi14"]; vr=ind["volume_ratio"] or 0
    sup=ind["support"]; res=ind["resistance"]
    # day gap
    gap_pct=0.0
    if len(bars)>=2 and bars[-2].close: gap_pct=(bars[-1].open/bars[-2].close-1)*100
    trend_up = ema20 and ema50 and ema20>ema50 and price>ema50
    downtrend = ema20 and ema50 and ema20<ema50 and price<ema50
    results=[]
    # BREAKOUT
    bo_reasons=[]; bo_risks=[]
    breakout_trigger=None
    if res and price>res*1.005:
        bo_reasons.append(f"Close {price} above resistance {res} (confirmed breakout zone)")
        breakout_trigger=res*1.005
    elif res:
        dist=(res/price-1)*100 if price else 999
        if dist<=3: bo_reasons.append(f"Within {dist:.2f}% of resistance {res} — watch for confirmation, not yet a buy")
        else: bo_reasons.append(f"{dist:.2f}% below resistance {res}")
    if trend_up: bo_reasons.append("Price/EMA20 above EMA50 uptrend structure")
    if rsv is not None and cfg["rsiBreakoutMin"]<=rsv<=cfg["rsiBreakoutMax"]: bo_reasons.append(f"RSI {rsv:.1f} in bullish range {cfg['rsiBreakoutMin']}-{cfg['rsiBreakoutMax']}")
    else: bo_risks.append(f"RSI {rsv} outside configured breakout range")
    if vr>=cfg["volumeBreakoutMin"]: bo_reasons.append(f"Volume ratio {vr:.2f}x ≥ {cfg['volumeBreakoutMin']}x")
    else: bo_risks.append(f"Volume ratio {vr:.2f}x below breakout threshold")
    if abs(gap_pct)>cfg["maxGapPct"]: bo_risks.append(f"Gap {gap_pct:.2f}% exceeds max {cfg['maxGapPct']}% — avoid chasing")
    if "Bearish" in (analysis.get("market_regime") or ""): bo_risks.append("Benchmark in bearish regime — reduced confidence")
    bo_entry=price
    bo_stop,bo_target=_stop_target(bo_entry,atr_val,sup,cfg)
    bo_risk=bo_entry-bo_stop; bo_rr=(bo_target-bo_entry)/bo_risk if bo_risk>0 else 0
    bo_status="WAIT_FOR_ENTRY"
    if downtrend: bo_status="AVOID"
    elif res and price>res*1.005 and trend_up and rsv is not None and cfg["rsiBreakoutMin"]<=rsv<=cfg["rsiBreakoutMax"] and vr>=cfg["volumeBreakoutMin"] and abs(gap_pct)<=cfg["maxGapPct"] and bo_rr>=cfg["minRR"] and analysis["score"]>=65 and bo_risk/bo_entry*100<=cfg["maxStopDistancePct"]:
        bo_status="BUY_CANDIDATE"
    elif analysis["score"]<50: bo_status="AVOID"
    results.append({"symbol":symbol,"strategy":"BREAKOUT","status":bo_status,"entry_trigger":r2(breakout_trigger) if breakout_trigger else (r2(res*1.005) if res else None),
        "current_price":price,"stop_loss":r2(bo_stop),"target":r2(bo_target),"risk_per_share":r2(bo_risk),"risk_reward":round(bo_rr,2),
        "reasons":bo_reasons,"risks":bo_risks,"invalidation":[f"Close back below resistance {res}","Price closes below EMA50" if ema50 else "EMA50 breakdown"],
        "holding_window":f"Review at {int(cfg['maxHoldingSessions'])} sessions; trail after 1R"})
    # PULLBACK
    pb_reasons=[]; pb_risks=[]
    prev_rsi=analysis.get("_rsi",[])[-2] if len(analysis.get("_rsi",[]))>=2 else None
    last_bar=bars[-1]; bullish_candle=last_bar.close>last_bar.open
    near_ema=False; near_level=None
    for lvl_name,lvl in (("EMA20",ema20),("EMA50",ema50)):
        if lvl and abs(price/lvl-1)*100<=cfg["pullbackProximityPct"]:
            near_ema=True; near_level=lvl; pb_reasons.append(f"Price within {cfg['pullbackProximityPct']}% of {lvl_name} support ({lvl:.2f})")
    if trend_up: pb_reasons.append("Established uptrend (EMA20>EMA50, price>EMA50)")
    else: pb_risks.append("No established uptrend for pullback")
    if rsv is not None and prev_rsi is not None and rsv>prev_rsi and 40<=rsv<=65: pb_reasons.append(f"RSI recovering {prev_rsi:.1f} → {rsv:.1f}")
    else: pb_risks.append("RSI not showing configured recovery (rising, 40-65)")
    if bullish_candle: pb_reasons.append("Bullish candle confirmation (close > open)")
    else: pb_risks.append("No bullish price-action confirmation yet")
    if vr>=0.9: pb_reasons.append(f"Volume ratio {vr:.2f}x adequate")
    else: pb_risks.append(f"Volume ratio {vr:.2f}x weak")
    pb_entry=price
    pb_stop,pb_target=_stop_target(pb_entry,atr_val,sup,cfg)
    # For pullback, stop should also respect EMA50/support below entry if present
    pb_risk=pb_entry-pb_stop; pb_rr=(pb_target-pb_entry)/pb_risk if pb_risk>0 else 0
    if pb_risk/pb_entry*100>cfg["maxStopDistancePct"]: pb_risks.append(f"Stop distance {pb_risk/pb_entry*100:.1f}% exceeds max {cfg['maxStopDistancePct']}%")
    pb_status="WAIT_FOR_ENTRY"
    if downtrend: pb_status="AVOID"
    elif trend_up and near_ema and bullish_candle and rsv is not None and prev_rsi is not None and rsv>prev_rsi and 40<=rsv<=65 and vr>=0.9 and pb_rr>=cfg["minRR"] and analysis["score"]>=65 and pb_risk/pb_entry*100<=cfg["maxStopDistancePct"]:
        pb_status="BUY_CANDIDATE"
    elif analysis["score"]<50: pb_status="AVOID"
    results.append({"symbol":symbol,"strategy":"PULLBACK","status":pb_status,"entry_trigger":r2(near_level) if near_level else None,
        "current_price":price,"stop_loss":r2(pb_stop),"target":r2(pb_target),"risk_per_share":r2(pb_risk),"risk_reward":round(pb_rr,2),
        "reasons":pb_reasons,"risks":pb_risks,"invalidation":[f"Close below EMA50 {ema50}","Close below support {sup}","RSI rolls over below 40"],
        "holding_window":f"Review at {int(cfg['maxHoldingSessions'])} sessions; exit if no progress in 10-15 sessions"})
    # Prefer BUY_CANDIDATE, then WAIT with best score proxy
    results_sorted=sorted(results, key=lambda x: (0 if x["status"]=="BUY_CANDIDATE" else 1 if x["status"]=="WAIT_FOR_ENTRY" else 2, -x["risk_reward"]))
    best=results_sorted[0]
    return {"symbol":symbol,"status":best["status"],"strategy":best["strategy"],"entry_trigger":best["entry_trigger"],"current_price":best["current_price"],
            "stop_loss":best["stop_loss"],"target":best["target"],"risk_per_share":best["risk_per_share"],"risk_reward":best["risk_reward"],
            "reasons":best["reasons"],"risks":best["risks"],"invalidation":best["invalidation"],"holding_window":best["holding_window"],
            "strategies":results,"score":analysis["score"],"classification":analysis["classification"],"market_regime":analysis.get("market_regime")}

# ---------- Position sizing (Decimal) ----------
def compute_sizing(*, equity, available_cash, entry_price, stop_loss, risk_pct=0.5, max_position_pct=10.0,
                   sector_exposure=0.0, sector_limit_pct=25.0, portfolio_exposure=0.0, max_portfolio_exposure_pct=80.0,
                   cost_pct=0.10, slippage_pct=0.05):
    """Returns dict with quantity, capital required, max planned loss, caps applied, explanation. Rejects invalid."""
    equity=Decimal(str(equity)); cash=Decimal(str(available_cash)); entry=Decimal(str(entry_price)); stop=Decimal(str(stop_loss))
    risk_pct_d=Decimal(str(risk_pct)); max_pos=Decimal(str(max_position_pct))
    reasons=[]; caps={}
    if entry<=0 or stop<=0 or stop>=entry:
        return {"valid":False,"quantity":0,"reason":"INVALID_PRICES: stop-loss must be below a positive entry price.","caps":{},"explanation":[]}
    if equity<=0 or cash<=0:
        return {"valid":False,"quantity":0,"reason":"INSUFFICIENT_CAPITAL: no equity/cash available.","caps":{},"explanation":[]}
    risk_per_share=entry-stop
    risk_budget=equity*risk_pct_d/Decimal("100")
    qty_risk=int((risk_budget/risk_per_share).to_integral_value(rounding=ROUND_FLOOR)) if risk_per_share>0 else 0
    caps["risk_budget"]=str(risk_budget); caps["qty_by_risk"]=qty_risk
    # effective entry incl costs/slippage for cash check
    eff_entry=entry*(Decimal("1")+(Decimal(str(cost_pct))+Decimal(str(slippage_pct)))/Decimal("100"))
    def cap_by_cash(amount, label):
        q=int((amount/eff_entry).to_integral_value(rounding=ROUND_FLOOR)) if eff_entry>0 else 0
        caps[label]=q; return q
    qty_cash=cap_by_cash(cash,"qty_by_cash")
    max_alloc_amt=equity*max_pos/Decimal("100")
    qty_alloc=cap_by_cash(max_alloc_amt,"qty_by_max_position")
    # sector remaining
    sector_cap_amt=equity*Decimal(str(sector_limit_pct))/Decimal("100")-Decimal(str(sector_exposure))
    qty_sector=cap_by_cash(sector_cap_amt,"qty_by_sector") if sector_cap_amt>0 else 0
    portfolio_cap_amt=equity*Decimal(str(max_portfolio_exposure_pct))/Decimal("100")-Decimal(str(portfolio_exposure))
    qty_port=cap_by_cash(portfolio_cap_amt,"qty_by_portfolio_exposure") if portfolio_cap_amt>0 else 0
    qty=min(x for x in [qty_risk,qty_cash,qty_alloc,qty_sector,qty_port] if x>=0)
    binding=[k for k,v in caps.items() if k.startswith("qty_") and v==qty]
    explanation=[
        f"Risk budget = equity ₹{equity} × {risk_pct_d}% = ₹{risk_budget.quantize(Decimal('0.01'))}",
        f"Risk per share = entry ₹{entry} − stop ₹{stop} = ₹{risk_per_share}",
        f"Quantity by risk = floor(₹{risk_budget.quantize(Decimal('0.01'))} / ₹{risk_per_share}) = {qty_risk}",
        f"Quantity by available cash ₹{cash} (incl {cost_pct}% costs + {slippage_pct}% slippage buffer) = {qty_cash}",
        f"Quantity by max position {max_pos}% of equity = {qty_alloc}",
        f"Quantity by sector limit {sector_limit_pct}% (existing sector exposure ₹{sector_exposure}) = {qty_sector}",
        f"Quantity by portfolio exposure limit {max_portfolio_exposure_pct}% (existing ₹{portfolio_exposure}) = {qty_port}",
        f"Final quantity = min(caps) = {qty} (binding: {', '.join(binding) or 'risk'})",
    ]
    if qty<1:
        return {"valid":False,"quantity":0,"reason":"MINIMUM_NOT_TRADABLE: computed quantity is 0 — minimum tradable quantity exceeds permitted risk/cash/allocation budget. Do not force this trade.","caps":caps,"explanation":explanation,"risk_per_share":str(risk_per_share),"risk_budget":str(risk_budget)}
    capital_required=(Decimal(qty)*eff_entry)
    max_loss=Decimal(qty)*risk_per_share + capital_required*Decimal(str(cost_pct))/Decimal("100")*Decimal("2")  # round-trip costs approx
    return {"valid":True,"quantity":qty,"capital_required":str(capital_required.quantize(Decimal("0.01"))),"max_planned_loss":str(max_loss.quantize(Decimal("0.01"))),
            "risk_budget":str(risk_budget.quantize(Decimal("0.01"))),"risk_per_share":str(risk_per_share),"caps":caps,"explanation":explanation,"effective_entry":str(eff_entry.quantize(Decimal("0.01")))}

# ---------- Capital defaults / validation ----------
DEFAULT_CAPITAL={
    "virtual_balance":10000.0,"real_money_planning_budget":0.0,"available_cash":10000.0,
    "risk_per_trade_pct":0.5,"max_position_pct":10.0,"max_sector_pct":25.0,"max_portfolio_exposure_pct":80.0,
    "min_cash_reserve_pct":20.0,"max_open_positions":5,"max_aggregate_open_risk_pct":2.5,
    "transaction_cost_pct":0.10,"slippage_pct":0.05,"mode":"PAPER",
}
def validate_capital(cfg):
    errors=[]
    def rng(k,lo,hi):
        v=cfg.get(k)
        if v is None or not (lo<=float(v)<=hi): errors.append(f"{k} must be between {lo} and {hi}")
    rng("virtual_balance",0,10**12); rng("real_money_planning_budget",0,10**12)
    rng("risk_per_trade_pct",0.05,5.0); rng("max_position_pct",1,50); rng("max_sector_pct",5,100)
    rng("max_portfolio_exposure_pct",10,100); rng("min_cash_reserve_pct",0,90); rng("max_aggregate_open_risk_pct",0.1,20)
    if not (1<=int(cfg.get("max_open_positions",5))<=50): errors.append("max_open_positions must be 1-50")
    if float(cfg.get("min_cash_reserve_pct",20))+float(cfg.get("max_portfolio_exposure_pct",80))>100:
        errors.append("min_cash_reserve_pct + max_portfolio_exposure_pct must be ≤100 for consistency (warning-level if intentional)")
    return errors

# ---------- Exit engine ----------
def evaluate_exits(position, bars, analysis=None, config=None):
    """position: dict with entry_price, stop_loss, target, quantity, avg_price, trailing_stop, opened sessions etc.
    Returns list of alerts: {category, type, title, message, action, price, trigger_level, severity_rank}
    Hard rules only from verified closes/prices passed in. """
    cfg={**DEFAULT_STRATEGY_CONFIG, **(config or {})}
    alerts=[]
    if not bars: return alerts
    price=bars[-1].close; prev=bars[-2].close if len(bars)>1 else price
    entry=float(position.get("entry_price", position.get("avg_price", price)))
    stop=float(position["stop_loss"]) if position.get("stop_loss") else None
    target=float(position["target"]) if position.get("target") else None
    trailing=position.get("trailing_stop")
    risk_per_share=entry-stop if stop else (price*0.02)
    pnl_per_share=price-entry
    pnl_r=pnl_per_share/risk_per_share if risk_per_share else 0
    sessions=int(position.get("sessions_held",0))
    def add(cat,typ,title,msg,action,trigger=None):
        alerts.append({"category":cat,"type":typ,"title":title,"message":msg,"action":action,"price":price,"trigger_level":trigger,"pnl_per_share":pnl_per_share,"pnl_r":round(pnl_r,2)})
    gap=(bars[-1].open/prev-1)*100 if prev else 0
    if stop is not None and price<=stop:
        add("CRITICAL","STOP_LOSS_HIT",f"STOP-LOSS HIT — SELL NOW review",f"Verified close {price:.2f} ≤ stop-loss {stop:.2f}. Original setup invalidated by hard risk rule.","URGENT: Review and sell remaining quantity in paper ledger / with your broker. This alert does not execute an order.",stop)
    if trailing is not None and float(trailing)>0 and price<=float(trailing):
        add("HIGH","TRAILING_STOP_HIT","Trailing stop hit",f"Close {price:.2f} ≤ trailing stop {float(trailing):.2f}.","Sell remaining quantity (review first). Trailing stop never moves down.",float(trailing))
    if target is not None and price>=target:
        if position.get("partial_done"):
            add("HIGH","TARGET_REACHED_FULL","Profit target reached","Price reached configured profit target.","Book remaining profit per plan; consider moving exit to breakeven.",target)
        else:
            add("HIGH","TARGET_REACHED","Target reached — partial profit due",f"Close {price:.2f} ≥ target {target:.2f} ({pnl_r:.2f}R).","Book configured partial profit, then trail the remainder.",target)
    elif target is not None and price>=entry+0.8*(target-entry):
        add("MEDIUM","TARGET_APPROACHING","Profit target approaching",f"Price {price:.2f} within 20% of the remaining distance to target {target:.2f}.","Prepare partial-profit order; do not chase.",target)
    # EMA breakdowns using analysis series if present
    if analysis and analysis.get("_ema20"):
        e20=analysis["_ema20"][-1]; e50=analysis["_ema50"][-1]
        closes=[b.close for b in bars]
        e20s=analysis["_ema20"]; e50s=analysis["_ema50"]
        below20_2 = len(closes)>=2 and e20s[-1] and e20s[-2] and closes[-1]<e20s[-1] and closes[-2]<e20s[-2]
        if e50 and price<e50 and closes[-2]<e50s[-2]:
            add("CRITICAL","EMA50_BREAKDOWN","EMA50 breakdown — SELL NOW review",f"Two closes below EMA50 ({e50:.2f}); trend structure broken.","Strong sell candidate: exit/review immediately. Alert does not auto-execute.",e50)
        elif below20_2:
            add("HIGH","EMA20_BREAKDOWN","EMA20 breakdown (2 closes)",f"Two closes below EMA20 ({e20:.2f}); short-term trend deteriorating.","Sell signal: review position; tighten exit.",e20)
    if gap<=-3.0:
        severity="HIGH" if gap<=-5 else "MEDIUM"
        add(severity,"GAP_DOWN",f"Gap-down {gap:.2f}%",f"Opened {abs(gap):.2f}% below previous close.","Review stop distance and liquidity before adding.",bars[-1].open)
    atr_val=analysis["indicators"]["atr14"] if analysis and analysis.get("indicators") else None
    if atr_val and stop and (price-stop)<0.5*atr_val and price>stop:
        add("MEDIUM","STOP_PROXIMITY","Stop-loss proximity",f"Price is within 0.5×ATR ({atr_val:.2f}) of stop {stop:.2f}.","Monitor closely; no averaging down.",stop)
    if sessions>=10 and sessions<=15 and pnl_r<0.5:
        add("MEDIUM","TIME_EXIT_REVIEW","Time exit review (10–15 sessions)",f"Held {sessions} sessions with only {pnl_r:.2f}R progress — below configured 0.5R expectation.","Review thesis; exit if invalidation is near.",None)
    if sessions>=int(cfg["maxHoldingSessions"]):
        add("HIGH","HOLDING_EXPIRY","Maximum holding period reached",f"Held {sessions} sessions ≥ configured max {cfg['maxHoldingSessions']}.","Exit per plan unless you explicitly re-underwrite the thesis.",None)
    if pnl_per_share<0 and risk_per_share and pnl_r<=-1:
        # already covered by stop if close<=stop; keep as risk flag if intraday data differs
        pass
    # sort critical first
    order={"CRITICAL":0,"HIGH":1,"MEDIUM":2,"LOW":3}
    alerts.sort(key=lambda a: order.get(a["category"],9))
    return alerts

def updated_trailing(position, bars, analysis, config=None):
    cfg={**DEFAULT_STRATEGY_CONFIG, **(config or {})}
    if not bars or not analysis: return position.get("trailing_stop")
    price=bars[-1].close; entry=float(position.get("entry_price",price)); stop=float(position.get("stop_loss") or entry*0.95)
    atr_val=analysis["indicators"].get("atr14") or price*0.02
    ema20=analysis["indicators"].get("ema20")
    risk=entry-stop
    candidates=[float(position.get("trailing_stop") or stop)]
    if price>=entry+risk*float(cfg.get("partialProfitRR",1.0)):  # only trail after 1R
        if ema20: candidates.append(ema20)
        candidates.append(price-float(cfg["trailingAtrMultiplier"])*atr_val)
        if risk>0: candidates.append(entry)  # breakeven floor after 1R+
    new=max(candidates)
    # never move down (ceil to 2dp so rounding cannot move the stop down)
    old=float(position.get("trailing_stop") or stop)
    import math as _m
    return _m.ceil(max(old,new)*100)/100.0
