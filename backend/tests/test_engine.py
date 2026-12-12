import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__),".."))
os.environ["PYTHONIOENCODING"]="utf-8"
from decimal import Decimal
from app.providers import DemoProvider
from app.engine import analyze, evaluate_strategies, compute_sizing, evaluate_exits, updated_trailing
from app.domain import Bar
from datetime import date, timedelta

p=DemoProvider()
def bars_uptrend(n=300, start=100.0, drift=0.003):
    out=[]; price=start; d=date(2024,1,1)
    for i in range(n):
        o=price; price*= (1+drift); c=price
        out.append(Bar(date=d+timedelta(days=i), open=o, high=max(o,c)*1.01, low=min(o,c)*0.99, close=c, volume=100000))
    return out

def test_sizing_risk_formula():
    s=compute_sizing(equity=10000, available_cash=10000, entry_price=100, stop_loss=95, risk_pct=0.5)
    # risk budget 50, risk/share 5 => qty by risk 10; max position 10% =1000 => ~9 after costs
    assert s["valid"] and s["quantity"]>=1 and s["quantity"]<=10
    assert Decimal(s["risk_budget"])==Decimal("50.00")
    assert "Risk budget" in s["explanation"][0]

def test_sizing_rejects_invalid_and_zero_qty():
    assert compute_sizing(equity=10000,available_cash=10000,entry_price=100,stop_loss=105)["valid"] is False
    # expensive stock, tiny risk budget
    s=compute_sizing(equity=10000,available_cash=10000,entry_price=5000,stop_loss=4900,risk_pct=0.5)
    assert s["valid"] is False  # risk budget 50 / 100 =0

def test_scoring_breakdown_sums_to_100_max():
    bars=bars_uptrend(); a=analyze("TEST",bars,None,None)
    assert sum(b["score"] for b in a["breakdown"])<=100.01
    assert sum(b["max"] for b in a["breakdown"])==100
    assert 0<=a["score"]<=100

def test_insufficient_data():
    a=analyze("X",bars_uptrend(10),None,None)
    assert a["indicators"]=={} or a["score"]==0

def test_exit_stop_loss_critical():
    bars=bars_uptrend(50)
    # force last close below stop
    b=bars[-1]; bars[-1]=Bar(b.date,b.open,b.high,b.low,90.0,b.volume)
    pos={"entry_price":100,"avg_price":100,"stop_loss":95,"target":110,"trailing_stop":95,"sessions_held":3}
    alerts=evaluate_exits(pos,bars,None)
    assert any(a["category"]=="CRITICAL" and a["type"]=="STOP_LOSS_HIT" for a in alerts)

def test_trailing_never_moves_down():
    bars=bars_uptrend(300)
    a=analyze("T",bars,None,None)
    pos={"entry_price":bars[-260].close,"stop_loss":bars[-260].close*0.95,"trailing_stop":bars[-1].close*0.99}
    new=updated_trailing(pos,bars,a)
    assert new>=pos["trailing_stop"]

def test_demo_provider_deterministic_and_labelled():
    b1=p.history("RELIANCE",50); b2=p.history("RELIANCE",50)
    assert [x.close for x in b1]==[x.close for x in b2]
    assert p.source=="DEMO_SYNTHETIC"
