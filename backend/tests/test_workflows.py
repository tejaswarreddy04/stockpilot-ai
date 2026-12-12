import os, sys, uuid
sys.path.insert(0, os.path.join(os.path.dirname(__file__),".."))
os.environ.setdefault("SCHEDULER_ENABLED","false")
os.environ.setdefault("DATABASE_URL","sqlite:///./test_stockpilot.db")
import pytest
from fastapi import HTTPException as FE
from fastapi.testclient import TestClient
from app.main import app
import app.main as main_module
from app.db import init_db

@pytest.fixture(scope="module")
def client():
    init_db(); return TestClient(app)

@pytest.fixture(scope="module")
def auth(client):
    email=os.environ.get("TEST_OWNER_EMAIL","")
    if not email: pytest.skip("run test_api/test_mfa first to create the shared test owner")
    r=client.post("/api/auth/login", json={"email":email,"password":"longpassword123"})
    assert r.status_code==200, r.text
    d=r.json()
    if d.get("mfa_required"): pytest.skip("MFA still enabled on shared test owner")
    return {"X-CSRF-Token":d["csrf_token"]}

def _buy_one(client, auth):
    client.put("/api/capital", headers=auth, json={"virtual_balance":500000,"available_cash":500000,"max_position_pct":10})
    sr=client.post("/api/scanner/run", headers=auth, json={"limit":50,"offset":0}); assert sr.status_code==200
    buys=[x for x in sr.json()["results"] if x["status"]=="BUY_CANDIDATE"]
    if not buys: pytest.skip("no BUY candidate in demo slice")
    sym=buys[0]["symbol"]
    r=client.post("/api/proposals", headers=auth, json={"symbol":sym,"side":"BUY"}); assert r.status_code==200, r.text
    pid=r.json()["id"]
    r=client.post(f"/api/proposals/{pid}/approve", headers=auth, json={"idempotency_key":f"sellflow-{uuid.uuid4()}"}); assert r.status_code==200, r.text
    return sym

def test_kill_switch_blocks_proposals(client, auth):
    r=client.post("/api/system/kill-switch", headers=auth, json={"enabled":True,"reason":"test"}); assert r.status_code==200
    r=client.post("/api/proposals", headers=auth, json={"symbol":"RELIANCE","side":"BUY"}); assert r.status_code==403
    r=client.post("/api/system/kill-switch", headers=auth, json={"enabled":False,"reason":"test done"}); assert r.status_code==200

def test_sell_flow_realizes_and_closes(client, auth):
    sym=_buy_one(client, auth)
    pf=client.get("/api/portfolio"); pos=[p for p in pf.json()["positions"] if p["symbol"]==sym][0]
    r=client.post("/api/proposals", headers=auth, json={"symbol":sym,"side":"SELL","quantity":pos["quantity"]}); assert r.status_code==200, r.text
    pid=r.json()["id"]
    cash_before=client.get("/api/capital").json()["capital"]["available_cash"]
    r=client.post(f"/api/proposals/{pid}/approve", headers=auth, json={"idempotency_key":f"sell-{uuid.uuid4()}"}); assert r.status_code==200, r.text
    tx=r.json()["transaction"]; assert tx["side"]=="SELL"
    cash_after=client.get("/api/capital").json()["capital"]["available_cash"]
    assert cash_after!=cash_before
    pf=client.get("/api/portfolio"); assert not [p for p in pf.json()["positions"] if p["symbol"]==sym]

def test_data_failure_creates_critical_alert(client, auth, monkeypatch):
    sym=_buy_one(client, auth)
    def boom(symbol, days=None): raise FE(503,"provider down (test)")
    monkeypatch.setattr(main_module,"provider_bars",boom)
    r=client.post("/api/alerts/evaluate", headers=auth)
    monkeypatch.undo()
    assert r.status_code==200, r.text
    notes=client.get("/api/notifications?category=CRITICAL&limit=20").json()["items"]
    assert any(n["type"]=="DATA_FAILURE" and n["symbol"]==sym for n in notes)
