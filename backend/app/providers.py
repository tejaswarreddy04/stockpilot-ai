"""Market data provider abstraction.

DemoProvider: deterministic synthetic series, ALWAYS labelled DEMO_SYNTHETIC.
HttpProvider: configurable legitimate provider adapter. Expects JSON:
  GET {BASE}/history?symbol=RELIANCE.NS&days=400  -> {"bars":[{date,open,high,low,close,volume},...]}
  GET {BASE}/quote?symbols=RELIANCE.NS,TCS.NS    -> {"quotes":[{symbol,price,prev_close,timestamp}]}
Or single quote. API key sent as X-API-Key header from env only.
Never falls back to demo silently: errors raise ProviderUnavailable.
"""
from __future__ import annotations
import hashlib, json, math, random, time, urllib.request, urllib.error
from datetime import date, timedelta
from abc import ABC, abstractmethod
from .config import settings
from .domain import Bar, Quote

class ProviderUnavailable(Exception): pass

# Curated liquid NSE universe (not claimed exhaustive). Provider adapters can expand it.
UNIVERSE = [
 ("RELIANCE","Reliance Industries","Energy"),("TCS","Tata Consultancy Services","IT"),("HDFCBANK","HDFC Bank","Banking"),
 ("INFY","Infosys","IT"),("ICICIBANK","ICICI Bank","Banking"),("SBIN","State Bank of India","Banking"),
 ("BHARTIARTL","Bharti Airtel","Telecom"),("ITC","ITC","Consumer"),("HINDUNILVR","Hindustan Unilever","Consumer"),
 ("BAJFINANCE","Bajaj Finance","Finance"),("KOTAKBANK","Kotak Mahindra Bank","Banking"),("LT","Larsen & Toubro","Infrastructure"),
 ("AXISBANK","Axis Bank","Banking"),("MARUTI","Maruti Suzuki","Auto"),("TATAMOTORS","Tata Motors","Auto"),
 ("SUNPHARMA","Sun Pharma","Pharma"),("TITAN","Titan Company","Consumer"),("ULTRACEMCO","UltraTech Cement","Cement"),
 ("NESTLEIND","Nestle India","Consumer"),("WIPRO","Wipro","IT"),("HCLTECH","HCL Technologies","IT"),
 ("ONC","Oil & Natural Gas Corp","Energy"),("NTPC","NTPC","Power"),("POWERGRID","Power Grid Corp","Power"),
 ("JSWSTEEL","JSW Steel","Metals"),("TATASTEEL","Tata Steel","Metals"),("HINDALCO","Hindalco","Metals"),
 ("COALINDIA","Coal India","Energy"),("BAJAJFINSV","Bajaj Finserv","Finance"),("ADANIPORTS","Adani Ports","Infrastructure"),
 ("ADANIENT","Adani Enterprises","Conglomerate"),("GRASIM","Grasim Industries","Cement"),("BRITANNIA","Britannia","Consumer"),
 ("HEROMOTOCO","Hero MotoCorp","Auto"),("EICHERMOT","Eicher Motors","Auto"),("M&M","Mahindra & Mahindra","Auto"),
 ("DRREDDY","Dr Reddy's","Pharma"),("CIPLA","Cipla","Pharma"),("DIVISLAB","Divi's Laboratories","Pharma"),
 ("ASIANPAINT","Asian Paints","Consumer"),("PIDILITE","Pidilite Industries","Consumer"),("POLICYBZR","PB Fintech (Policybazaar)","Finance"),
 ("INDUSINDBK","IndusInd Bank","Banking"),("BANKBARODA","Bank of Baroda","Banking"),("PNB","Punjab National Bank","Banking"),
 ("CANBK","Canara Bank","Banking"),("TATAPOWER","Tata Power","Power"),("VEDLTA","Vedanta","Metals"),
 ("ZOMATO","Zomato (Eternal)","Consumer"),("HAL","Hindustan Aeronautics","Defence"),
 ("BEL","Bharat Electronics","Defence"),("IRCTC","Indian Railway Catering","Consumer"),
 ("DMART","Avenue Supermarts","Consumer"),("TRENT","Trent","Consumer"),("VBL","Varun Beverages","Consumer"),
 ("JIOFIN","Jio Financial","Finance"),("NHPC","NHPC","Power"),("RECLTD","REC","Finance"),
 ("PFC","Power Finance Corp","Finance"),("IRFC","Indian Railway Finance","Finance"),("LODHA","Macrotech Developers","Realty"),
 ("DLF","DLF","Realty"),("SIEMENS","Siemens India","Infrastructure"),("ABB","ABB India","Infrastructure"),
 ("BOSCHLTD","Bosch","Auto"),("BALKRISIND","Balkrishna Industries","Auto"),("APOLLOHOSP","Apollo Hospitals","Pharma"),
 ("KIMS","KIMS Hospitals","Pharma"),("NYKAA","FSN E-Commerce (Nykaa)","Consumer"),("MOTHERSON","Samvardhana Motherson","Auto"),
 ("UNIONBANK","Union Bank of India","Banking"),("IOB","Indian Overseas Bank","Banking"),
]
# Fix accidental ONGC typo guard
UNIVERSE = [("ONGC" if s=="ONC" else s, n, sec) for s,n,sec in UNIVERSE]
UNIVERSE_MAP = {s:{"symbol":s,"name":n,"sector":sec,"exchange":"NSE"} for s,n,sec in UNIVERSE}

def _seed(symbol: str) -> int:
    return int(hashlib.sha256(("stockpilot-demo-v1:"+symbol).encode()).hexdigest()[:8], 16)

def _business_days(end: date, n: int):
    days=[]; d=end
    while len(days)<n:
        if d.weekday()<5: days.append(d)
        d-=timedelta(days=1)
    return list(reversed(days))

BASE_PRICES = {"RELIANCE":2980,"TCS":4100,"HDFCBANK":1720,"INFY":1850,"ICICIBANK":1180,"SBIN":820,"ITC":490,"BHARTIARTL":1450}
def _base_price(symbol):
    if symbol in BASE_PRICES: return float(BASE_PRICES[symbol])
    return 300 + (_seed(symbol) % 2200)

class DemoProvider:
    name="demo"; source="DEMO_SYNTHETIC"; delay_note="DEMO MODE — synthetic deterministic data, not live market data"
    def universe(self): return list(UNIVERSE_MAP.values())
    def history(self, symbol: str, days: int = 400):
        symbol=symbol.upper().replace(".NS","").replace(".BO","")
        if symbol in ("^NSEI","NIFTY","NIFTY50"):
            base=24500.0; drift=0.00035; vol=0.009; seed=_seed("NIFTY50")
            sym_out="^NSEI"
        elif symbol in ("^NSEMD","NIFTY500"):
            base=21500.0; drift=0.0004; vol=0.010; seed=_seed("NIFTY500"); sym_out="^NSEMD"
        elif symbol in UNIVERSE_MAP:
            base=_base_price(symbol); seed=_seed(symbol); sym_out=symbol
            # deterministic per-symbol drift/vol so backtests/scans are reproducible
            r=random.Random(seed); drift=r.uniform(-0.0002,0.0009); vol=r.uniform(0.011,0.022)
        else:
            # Unknown symbol in demo: still deterministic but flagged via caller unknown check
            raise ProviderUnavailable(f"Symbol {symbol} not in demo universe. Configure a live provider for broader coverage.")
        rng=random.Random(seed)
        end=date.today()
        dates=_business_days(end, days)
        # Walk backwards from a starting level so last close ~= base
        closes=[0]*days; price=base
        rets=[rng.gauss(drift, vol) for _ in range(days)]
        # generate from end backwards
        prices=[base]
        for r in reversed(rets):
            prices.append(prices[-1]/(1+r))
        prices=list(reversed(prices))
        bars=[]
        for i,(d,c) in enumerate(zip(dates, prices)):
            o=prices[i-1] if i>0 else c/(1+rets[0])
            hi=max(o,c)*(1+abs(rng.gauss(0,vol*0.45)))
            lo=min(o,c)*(1-abs(rng.gauss(0,vol*0.45)))
            v=int(max(10000, rng.gauss(900000, 350000) * (1+abs(rets[i])*18)))
            bars.append(Bar(date=d, open=round(o,2), high=round(hi,2), low=round(lo,2), close=round(c,2), volume=v))
        return bars
    def quote(self, symbol: str) -> Quote:
        bars=self.history(symbol, 30)
        b=bars[-1]; prev=bars[-2].close if len(bars)>1 else b.open
        return Quote(symbol=symbol, price=b.close, prev_close=prev, timestamp=b.date.isoformat()+"T15:30:00", source=self.source, delay_note=self.delay_note)
    def benchmark_history(self, name="NIFTY50"):
        return self.history(name, 400)

class HttpProvider:
    name="http"; source="LIVE_PROVIDER"
    def __init__(self, base_url, api_key):
        if not base_url: raise ProviderUnavailable("MARKET_PROVIDER_BASE_URL not configured")
        self.base=base_url.rstrip("/"); self.key=api_key
    def universe(self): return list(UNIVERSE_MAP.values())
    def _get(self, path, params):
        qs="&".join(f"{k}={urllib.request.quote(str(v),safe='')}" for k,v in params.items())
        url=f"{self.base}{path}?{qs}" if params else f"{self.base}{path}"
        last=None
        for attempt in range(3):
            try:
                req=urllib.request.Request(url, headers={"X-API-Key":self.key,"Accept":"application/json","User-Agent":"StockPilotAI/1.0"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    return json.loads(r.read().decode())
            except Exception as e:
                last=e; time.sleep(0.5*(2**attempt))
        raise ProviderUnavailable(f"Market provider request failed after retries: {last}")
    def history(self, symbol, days=400):
        data=self._get("/history", {"symbol":symbol,"days":days})
        raw=data.get("bars") if isinstance(data,dict) else data
        if not raw: raise ProviderUnavailable("Provider returned no bars")
        bars=[]
        for x in raw:
            d=date.fromisoformat(str(x["date"])[:10])
            bars.append(Bar(d,float(x["open"]),float(x["high"]),float(x["low"]),float(x["close"]),int(float(x.get("volume",0)))))
        bars.sort(key=lambda b:b.date)
        return bars[-days:] if len(bars)>days else bars
    def quote(self, symbol):
        data=self._get("/quote", {"symbol":symbol})
        q=data.get("quote",data) if isinstance(data,dict) else data
        return Quote(symbol=symbol, price=float(q["price"]), prev_close=float(q.get("prev_close",q["price"])), timestamp=str(q.get("timestamp","")), source=self.source, delay_note=str(q.get("delay_note","Provider-reported")))
    def benchmark_history(self, name="NIFTY50"):
        sym="^NSEI" if name=="NIFTY50" else "^NSEMD"
        return self.history(sym,400)

def get_provider():
    if settings.market_provider=="http":
        return HttpProvider(settings.market_provider_base_url, settings.market_provider_api_key)
    return DemoProvider()

def provider_info():
    p=get_provider()
    is_demo=isinstance(p,DemoProvider)
    return {"name":settings.market_provider,"source":getattr(p,"source",""),"is_demo":is_demo,
            "mode":"DEMO MODE" if is_demo else "LIVE PROVIDER (verify delay from provider)",
            "delay_note":getattr(p,"delay_note","See provider terms"),"last_updated":date.today().isoformat()}
