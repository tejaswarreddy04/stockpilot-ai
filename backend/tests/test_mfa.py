import os, sys, uuid
sys.path.insert(0, os.path.join(os.path.dirname(__file__),".."))
os.environ.setdefault("SCHEDULER_ENABLED","false")
os.environ.setdefault("DATABASE_URL","sqlite:///./test_stockpilot.db")
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import init_db
from app.security import totp_code, encrypt_secret, decrypt_secret, verify_totp

@pytest.fixture(scope="module")
def client():
    init_db(); return TestClient(app)

def _login(c, email):
    r=c.post("/api/auth/login", json={"email":email,"password":"longpassword123"})
    assert r.status_code==200, r.text
    return r.json()

@pytest.fixture(scope="module")
def owner(client):
    email=os.environ.get("TEST_OWNER_EMAIL","")
    if email:
        d=_login(client,email); return email, d.get("csrf_token")
    email=f"mfa{uuid.uuid4().hex[:8]}@example.com"; os.environ["TEST_OWNER_EMAIL"]=email
    r=client.post("/api/auth/register", json={"email":email,"password":"longpassword123"})
    assert r.status_code in (200,201,403), r.text
    d=_login(client,email)
    if d.get("mfa_required"):  # leftover state from a previous run: complete with a fresh TOTP via DB-less path is impossible; fail loud
        pytest.skip("owner already has MFA enabled from a previous run — delete test DB for a clean run")
    return email, d["csrf_token"]

def test_totp_roundtrip():
    s=encrypt_secret("JBSWY3DPEHPK3PXP")
    assert decrypt_secret(s)=="JBSWY3DPEHPK3PXP" and s!= "JBSWY3DPEHPK3PXP"
    assert verify_totp("JBSWY3DPEHPK3PXP", totp_code("JBSWY3DPEHPK3PXP"))

def test_mfa_full_flow(client, owner):
    email, csrf = owner
    H={"X-CSRF-Token":csrf}
    r=client.post("/api/auth/mfa/setup", headers=H); assert r.status_code==200, r.text
    secret=r.json()["secret"]; assert r.json()["otpauth_url"].startswith("otpauth://totp/")
    r=client.post("/api/auth/mfa/enable", headers=H, json={"code":"000000"}); assert r.status_code==401
    r=client.post("/api/auth/mfa/enable", headers=H, json={"code":totp_code(secret)}); assert r.status_code==200, r.text
    backups=r.json()["backup_codes"]; assert len(backups)==8
    st=client.get("/api/auth/mfa/status"); assert st.json()["mfa_enabled"] is True
    client.post("/api/auth/logout", headers=H)
    d=_login(client,email)
    assert d.get("mfa_required") is True and d.get("mfa_challenge")
    assert "csrf_token" not in d
    assert client.get("/api/dashboard").status_code==401
    bad=client.post("/api/auth/mfa/verify", json={"challenge":d["mfa_challenge"],"code":"000000"}); assert bad.status_code==401
    ok=client.post("/api/auth/mfa/verify", json={"challenge":d["mfa_challenge"],"code":totp_code(secret)})
    assert ok.status_code==200, ok.text; H2={"X-CSRF-Token":ok.json()["csrf_token"]}
    assert client.get("/api/dashboard").status_code==200
    # backup code works once, then cannot be reused
    client.post("/api/auth/logout", headers=H2)
    d=_login(client,email)
    ok=client.post("/api/auth/mfa/verify", json={"challenge":d["mfa_challenge"],"code":backups[0]}); assert ok.status_code==200, ok.text
    client.post("/api/auth/logout", headers={"X-CSRF-Token":ok.json()["csrf_token"]})
    d=_login(client,email)
    reuse=client.post("/api/auth/mfa/verify", json={"challenge":d["mfa_challenge"],"code":backups[0]}); assert reuse.status_code==401
    # disable MFA (password + current TOTP), then password-only login works again
    ok=client.post("/api/auth/mfa/verify", json={"challenge":d["mfa_challenge"],"code":totp_code(secret)}); assert ok.status_code==200
    H3={"X-CSRF-Token":ok.json()["csrf_token"]}
    r=client.post("/api/auth/mfa/disable", headers=H3, json={"password":"longpassword123","code":totp_code(secret)}); assert r.status_code==200, r.text
    client.post("/api/auth/logout", headers=H3)
    d=_login(client,email); assert d.get("mfa_required") is not True and "csrf_token" in d

def test_change_password(client, owner):
    # Runs last in this module: changing password invalidates other sessions by design.
    email, _ = owner
    d=_login(client,email); H={"X-CSRF-Token":d["csrf_token"]}
    r=client.post("/api/auth/change-password", headers=H, json={"current_password":"wrong-password","new_password":"newlongpassword456"})
    assert r.status_code==401
    r=client.post("/api/auth/change-password", headers=H, json={"current_password":"longpassword123","new_password":"newlongpassword456"})
    assert r.status_code==200, r.text
    r=client.post("/api/auth/change-password", headers=H, json={"current_password":"newlongpassword456","new_password":"longpassword123"})
    assert r.status_code==200, r.text

def test_password_reset_flow(client, owner):
    email, _ = owner
    r=client.post("/api/auth/forgot-password", json={"email":email})
    assert r.status_code==200, r.text
    token=r.json().get("development_reset_token")
    if token:
        r=client.post("/api/auth/reset-password", json={"token":token,"new_password":"resetpassword789"})
        assert r.status_code==200, r.text
        r=client.post("/api/auth/login", json={"email":email,"password":"resetpassword789"})
        assert r.status_code==200, r.text
        H={"X-CSRF-Token":r.json()["csrf_token"]}
        r=client.post("/api/auth/change-password", headers=H, json={"current_password":"resetpassword789","new_password":"longpassword123"})
        assert r.status_code==200, r.text
