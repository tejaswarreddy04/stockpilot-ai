import os, sys, uuid
sys.path.insert(0, os.path.join(os.path.dirname(__file__),".."))
os.environ.setdefault("SCHEDULER_ENABLED","false")
os.environ.setdefault("DATABASE_URL","sqlite:///./test_stockpilot.db")
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import init_db

@pytest.fixture(scope="module")
def client():
    init_db()
    return TestClient(app)

def register_and_login(c):
    email=f"owner{uuid.uuid4().hex[:8]}@example.com"
    r=c.post("/api/auth/register", json={"email":email,"password":"longpassword123"})
    # first user allowed; subsequent module tests reuse login helper creating new only if registration open (no users case)
    if r.status_code in (200,201):
        pass
    elif r.status_code==403:
        # owner exists from earlier test: we need the first credentials stored
        email=os.environ.get("TEST_OWNER_EMAIL","")
        r2=c.post("/api/auth/login", json={"email":email,"password":"longpassword123"})
        assert r2.status_code==200, r2.text
        return r2.json()["csrf_token"]
    else:
        raise AssertionError(r.text)
    os.environ["TEST_OWNER_EMAIL"]=email
    r2=c.post("/api/auth/login", json={"email":email,"password":"longpassword123"})
    assert r2.status_code==200, r2.text
    return r2.json()["csrf_token"]

@pytest.fixture(scope="module")
def auth(client):
    csrf=register_and_login(client)
    return {"X-CSRF-Token":csrf}

def test_health(client):
    r=client.get("/api/health"); assert r.status_code==200 and r.json()["status"]=="ok"
    assert r.json()["provider"]["is_demo"] is True  # labelled demo, never fake-live

def test_public_registration(client):
    status=client.get("/api/auth/status")
    assert status.status_code==200
    assert status.json()["registration_open"] is True
    email=f"public{uuid.uuid4().hex[:8]}@example.com"
    r=client.post("/api/auth/register", json={"email":email,"password":"publicpassword123"})
    assert r.status_code==200, r.text
    r=client.post("/api/auth/login", json={"email":email,"password":"publicpassword123"})
    assert r.status_code==200, r.text

def test_auth_dashboard_capital(client, auth):
    r=client.get("/api/dashboard", headers=auth); assert r.status_code==200
    assert r.json()["capital"]["virtual_balance"]==10000
    assert r.json()["capital"]["mode"]=="PAPER"
    r=client.get("/api/capital", headers=auth); assert r.status_code==200
    r=client.put("/api/capital", headers=auth, json={"virtual_balance":25000,"risk_per_trade_pct":0.5})
    assert r.status_code==200 and r.json()["capital"]["virtual_balance"]==25000
    # restore
    client.put("/api/capital", headers=auth, json={"virtual_balance":100000})

def test_csrf_required(client):
    r=client.put("/api/capital", json={"virtual_balance":1})
    assert r.status_code in (401,403)

def test_scanner_and_stock(client, auth):
    r=client.post("/api/scanner/run", headers=auth, json={"limit":10,"offset":0}); assert r.status_code==200
    assert r.json()["count"]>=5
    r=client.get("/api/stocks/RELIANCE", headers=auth); assert r.status_code==200
    d=r.json(); assert "indicators" in d and "evaluation" in d and len(d["bars"])>50
    assert d["provider"]["source"]=="DEMO_SYNTHETIC"

def test_calculator(client, auth):
    r=client.post("/api/calculator/position-size", headers=auth, json={"capital":10000,"entry_price":100,"stop_loss":95,"risk_pct":0.5})
    assert r.status_code==200 and r.json()["valid"] is True

def test_paper_trade_flow(client, auth):
    # force large capital so at least one BUY candidate is affordable under 10% cap
    client.put("/api/capital", headers=auth, json={"virtual_balance":500000,"available_cash":500000,"max_position_pct":10})
    sr=client.post("/api/scanner/run", headers=auth, json={"limit":50,"offset":0}); assert sr.status_code==200
    r=client.get("/api/opportunities?kind=all", headers=auth); assert r.status_code==200
    buys=[x for x in r.json()["items"] if x["status"]=="BUY_CANDIDATE"]
    if not buys:
        pytest.skip("no BUY candidate in first scan slice under demo data")
    sym=buys[0]["symbol"]
    r=client.post("/api/proposals", headers=auth, json={"symbol":sym,"side":"BUY"})
    assert r.status_code==200, r.text
    pid=r.json()["id"]; key=f"test-{uuid.uuid4()}"
    r=client.post(f"/api/proposals/{pid}/approve", headers=auth, json={"idempotency_key":key}); assert r.status_code==200, r.text
    # idempotent replay with same key returns replay/existing, not double execution
    r2=client.post(f"/api/proposals/{pid}/approve", headers=auth, json={"idempotency_key":key}); assert r2.status_code==200
    pf=client.get("/api/portfolio", headers=auth); assert pf.status_code==200
    assert any(p["symbol"]==sym for p in pf.json()["positions"])
    # alerts evaluate should not crash
    r=client.post("/api/alerts/evaluate", headers=auth); assert r.status_code==200
    notes=client.get("/api/notifications", headers=auth); assert notes.status_code==200

def test_wait_is_not_buy_rejected(client, auth):
    # SUNPHARMA expected pullback buy in demo; if not, find a WAIT symbol from scan
    r=client.get("/api/opportunities?kind=wait", headers=auth)
    if r.json()["items"]:
        sym=r.json()["items"][0]["symbol"]
        rr=client.post("/api/proposals", headers=auth, json={"symbol":sym,"side":"BUY"})
        # may succeed if that symbol also has other-strategy BUY; only assert not 500
        assert rr.status_code in (200,409,422)

def test_ai_explain_fallback(client, auth):
    r=client.post("/api/ai/explain", headers=auth, json={"symbol":"RELIANCE"}); assert r.status_code==200
    e=r.json()["explanation"]; assert e["provider"]=="deterministic-template" or e["provider"].startswith("ai:")

def test_backtest_endpoint(client, auth):
    r=client.post("/api/backtest", headers=auth, json={"symbol":"RELIANCE","capital":100000}); assert r.status_code==200, r.text
    d=r.json(); assert "metrics" in d and "walk_forward" in d and "limitations" in d
