import os, sys, json, threading
sys.path.insert(0, os.path.join(os.path.dirname(__file__),".."))
os.environ.setdefault("SCHEDULER_ENABLED","false")
os.environ.setdefault("DATABASE_URL","sqlite:///./test_stockpilot.db")
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import pytest
from app.providers import HttpProvider, ProviderUnavailable, DemoProvider, get_provider
from app.config import settings

def _bars(n=30):
    out=[]; d=date(2026,1,1); p=100.0
    while len(out)<n:
        if d.weekday()<5: out.append({"date":d.isoformat(),"open":p,"high":p*1.01,"low":p*0.99,"close":p*1.002,"volume":12345}); p*=1.002
        d+=timedelta(days=1)
    return out

class Stub(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        u=urlparse(self.path); qs=parse_qs(u.query)
        if self.headers.get("X-API-Key")!="test-key-123":
            self.send_response(401); self.end_headers(); self.wfile.write(b'{"error":"bad key"}'); return
        if u.path=="/history":
            # intentionally reverse order to prove client sorts
            payload={"bars":list(reversed(_bars(30)))}
        elif u.path=="/quote":
            payload={"price":2990.5,"prev_close":2980.0,"timestamp":"2026-01-30T15:29:00","delay_note":"15-min delayed (stub)"}
        else:
            self.send_response(404); self.end_headers(); return
        body=json.dumps(payload).encode(); self.send_response(200); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)

@pytest.fixture(scope="module")
def stub():
    srv=ThreadingHTTPServer(("127.0.0.1",0),Stub); t=threading.Thread(target=srv.serve_forever,daemon=True); t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()

def test_http_provider_parses_sorts_and_quotes(stub):
    p=HttpProvider(stub,"test-key-123")
    bars=p.history("RELIANCE",30)
    assert len(bars)==30 and [b.date for b in bars]==sorted(b.date for b in bars)
    q=p.quote("RELIANCE"); assert q.price==2990.5 and q.prev_close==2980.0 and "15-min delayed" in q.delay_note and q.source=="LIVE_PROVIDER"

def test_http_provider_bad_key_surfaces_unavailable(stub):
    p=HttpProvider(stub,"wrong-key")
    with pytest.raises(ProviderUnavailable):
        p.quote("RELIANCE")

def test_http_provider_no_base_url():
    with pytest.raises(ProviderUnavailable):
        HttpProvider("","")

def test_factory_demo_default(monkeypatch):
    monkeypatch.setattr(settings,"market_provider","demo")
    assert isinstance(get_provider(),DemoProvider)

def test_factory_http_missing_base_fails_loud(monkeypatch):
    monkeypatch.setattr(settings,"market_provider","http"); monkeypatch.setattr(settings,"market_provider_base_url",""); monkeypatch.setattr(settings,"market_provider_api_key","k")
    with pytest.raises(ProviderUnavailable):
        get_provider()

def test_market_data_test_endpoint_demo():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.db import init_db
    init_db()
    c=TestClient(app)
    email=os.environ.get("TEST_OWNER_EMAIL","")
    if not email: pytest.skip("shared test owner needed")
    r=c.post("/api/auth/login", json={"email":email,"password":"longpassword123"}); d=r.json()
    if d.get("mfa_required"): pytest.skip("MFA enabled on shared owner")
    H={"X-CSRF-Token":d["csrf_token"]}
    r=c.post("/api/settings/market-data/test?symbol=RELIANCE", headers=H)
    assert r.status_code==200, r.text
    assert r.json()["ok"] is True and r.json()["provider"]["is_demo"] is True
