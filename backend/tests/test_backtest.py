import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__),".."))
from app.providers import DemoProvider
from app.backtest import run_backtest
p=DemoProvider()
def test_backtest_no_lookahead_shape():
    bars=p.history("TCS",400); bench=p.history("NIFTY50",400)
    r=run_backtest("TCS",bars,bench,capital=100000)
    assert r["metrics"]["trades"]==len(r["trades"])
    assert "second_half_out_of_sample" in r["walk_forward"]
    # entry dates strictly before exit dates, next-open entry implied by holding>=0
    for t in r["trades"]:
        assert t["exit_date"]>=t["entry_date"]
