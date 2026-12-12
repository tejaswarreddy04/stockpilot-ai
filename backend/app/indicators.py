"""Deterministic, pure-python technical indicators. No look-ahead: series[i] uses bars[0..i]."""
from __future__ import annotations
import math
from .domain import Bar

def closes(bars): return [b.close for b in bars]

def sma(values, period):
    out=[None]*len(values)
    if period<=0: return out
    s=0.0
    for i,v in enumerate(values):
        s+=v
        if i>=period: s-=values[i-period]
        if i>=period-1: out[i]=s/period
    return out

def ema(values, period):
    out=[None]*len(values)
    if not values: return out
    k=2/(period+1); seed=sum(values[:period])/period if len(values)>=period else values[0]
    for i,v in enumerate(values):
        if i<period-1: out[i]=None
        elif i==period-1: out[i]=seed; 
        else:
            prev=out[i-1] if out[i-1] is not None else seed
            out[i]=(v-prev)*k+prev
    # fill early None handled above; for i<period-1 stays None
    return out

def rsi(values, period=14):
    out=[None]*len(values)
    if len(values)<=period: return out
    gains=[]; losses=[]
    for i in range(1,len(values)):
        d=values[i]-values[i-1]; gains.append(max(d,0)); losses.append(max(-d,0))
    avg_g=sum(gains[:period])/period; avg_l=sum(losses[:period])/period
    out[period]=100-100/(1+avg_g/avg_l) if avg_l else 100.0
    for i in range(period, len(gains)):
        g=gains[i]; l=losses[i]
        avg_g=(avg_g*(period-1)+g)/period; avg_l=(avg_l*(period-1)+l)/period
        idx=i+1
        out[idx]=100-100/(1+avg_g/avg_l) if avg_l else 100.0
    return out

def macd(values, fast=12, slow=26, signal=9):
    ef=ema(values,fast); es=ema(values,slow)
    line=[(a-b) if a is not None and b is not None else None for a,b in zip(ef,es)]
    valid=[x for x in line if x is not None]
    sig=[None]*len(values)
    if len(valid)>=signal:
        s=ema(valid,signal)
        offset=len(values)-len(valid)
        for i,v in enumerate(s): sig[offset+i]=v
    hist=[(a-b) if a is not None and b is not None else None for a,b in zip(line,sig)]
    return line,sig,hist

def true_ranges(bars):
    out=[]
    for i,b in enumerate(bars):
        if i==0: out.append(b.high-b.low)
        else:
            pc=bars[i-1].close
            out.append(max(b.high-b.low, abs(b.high-pc), abs(b.low-pc)))
    return out

def atr(bars, period=14):
    tr=true_ranges(bars); out=[None]*len(bars)
    if len(tr)<period: return out
    a=sum(tr[:period])/period; out[period-1]=a
    for i in range(period, len(tr)):
        a=(a*(period-1)+tr[i])/period; out[i]=a
    return out

def bollinger(values, period=20, mult=2.0):
    ma=sma(values,period); upper=[None]*len(values); lower=[None]*len(values); width=[None]*len(values)
    for i in range(period-1,len(values)):
        window=values[i-period+1:i+1]; m=ma[i]
        var=sum((x-m)**2 for x in window)/period; sd=math.sqrt(var)
        upper[i]=m+mult*sd; lower[i]=m-mult*sd; width[i]=(upper[i]-lower[i])/m if m else None
    return ma,upper,lower,width

def adx(bars, period=14):
    n=len(bars); out=[None]*n
    if n<=period*2: return out
    trs=[]; pdms=[]; ndms=[]
    for i in range(1,n):
        up=bars[i].high-bars[i-1].high; dn=bars[i-1].low-bars[i].low
        pdms.append(up if up>dn and up>0 else 0.0); ndms.append(dn if dn>up and dn>0 else 0.0)
        trs.append(true_ranges(bars)[i])
    def wilder(vals):
        s=[0.0]*len(vals); s[period-1]=sum(vals[:period])
        for i in range(period,len(vals)): s[i]=s[i-1]-s[i-1]/period+vals[i]
        return s
    str_=wilder(trs); sp=wilder(pdms); sn=wilder(ndms)
    dx=[None]*len(trs)
    for i in range(len(trs)):
        if str_[i]==0: dx[i]=0
        else:
            p=100*abs(sp[i]-sn[i])/(sp[i]+sn[i]) if (sp[i]+sn[i]) else 0
            # DX proper: strength component
            pdi=100*sp[i]/str_[i]; ndi=100*sn[i]/str_[i]
            dx[i]=100*abs(pdi-ndi)/(pdi+ndi) if (pdi+ndi) else 0
    adx_vals=wilder(dx)  # approximate smoothing aligned later
    for i in range(len(trs)):
        if i>=period*2-1:
            window=dx[i-period+1:i+1]
            out[i+1]=sum(window)/period
    return out

def swing_highs_lows(bars, left=3, right=3):
    highs=[]; lows=[]
    for i in range(left, len(bars)-right):
        w=bars[i-left:i+right+1]
        if bars[i].high==max(b.high for b in w): highs.append((i,bars[i].date.isoformat(),bars[i].high))
        if bars[i].low==min(b.low for b in w): lows.append((i,bars[i].date.isoformat(),bars[i].low))
    return highs,lows

def support_resistance(bars, lookback=60):
    window=bars[-lookback-1:-1] if len(bars)>lookback+1 else bars[:-1]
    if not window: return None,None
    hs,ls=swing_highs_lows(bars)
    last=bars[-1].close
    res_candidates=[h for _,_,h in hs if h>last]
    sup_candidates=[l for _,_,l in ls if l<last]
    resistance=min(res_candidates) if res_candidates else max(b.high for b in window)
    support=max(sup_candidates) if sup_candidates else min(b.low for b in window)
    return support,resistance

def volume_ratio(bars, period=20):
    if len(bars)<=period: return None
    avg=sum(b.volume for b in bars[-period-1:-1])/period
    return bars[-1].volume/avg if avg else None

def pct_change(values):
    if len(values)<2 or values[0]==0: return 0.0
    return (values[-1]/values[0]-1)*100
