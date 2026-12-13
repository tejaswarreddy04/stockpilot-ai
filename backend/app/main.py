from __future__ import annotations
import asyncio, hashlib, json, re, smtplib, time
from collections import defaultdict, deque
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal, ROUND_FLOOR
from email.message import EmailMessage
from typing import Optional

from fastapi import FastAPI, Depends, Request, HTTPException, Cookie, Query, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from sqlalchemy import func, desc

from .config import settings
from .db import SessionLocal, User, SessionRow, UserSettings, GlobalSetting, Position, Transaction, Proposal, Notification, AuditLog, Watchlist, get_db, init_db, now
from .security import hash_password, verify_password, needs_rehash, token_hash, new_token, new_csrf, secure_compare
from .security import encrypt_secret, decrypt_secret, generate_totp_secret, verify_totp, otpauth_url, backup_code_hash, generate_backup_codes, verify_backup_code, make_mfa_challenge, parse_mfa_challenge, make_password_reset_token, parse_password_reset_token
from .providers import get_provider, UNIVERSE_MAP, provider_info, ProviderUnavailable
from .engine import analyze, evaluate_strategies, compute_sizing, validate_capital, DEFAULT_CAPITAL, DEFAULT_STRATEGY_CONFIG, evaluate_exits, updated_trailing
from .backtest import run_backtest
from .ai import explain as ai_explain
from .domain import Bar

app = FastAPI(title="StockPilot AI", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True, allow_methods=["GET","POST","PUT","DELETE"], allow_headers=["Content-Type","X-CSRF-Token","X-Idempotency-Key"])

# ---------- stats / cache (bounded, in-memory) ----------
STATS = {"requests":0,"latencies":deque(maxlen=200),"cache_hits":0,"cache_misses":0,"active_tasks":0,"last_provider_update":None,"provider_errors":0}
ANALYSIS_CACHE = {}
LAST_SCAN = {"at":None,"results":[]}
LOGIN_ATTEMPTS = defaultdict(list)

@app.middleware("http")
async def security_and_stats(request: Request, call_next):
    start=time.perf_counter()
    resp=await call_next(request)
    ms=(time.perf_counter()-start)*1000
    STATS["requests"]+=1; STATS["latencies"].append(ms)
    resp.headers["X-Content-Type-Options"]="nosniff"
    resp.headers["X-Frame-Options"]="DENY"
    resp.headers["Referrer-Policy"]="no-referrer"
    resp.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'"
    resp.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
    if settings.is_production:
        resp.headers["Strict-Transport-Security"]="max-age=31536000; includeSubDomains"
    return resp

# ---------- helpers ----------
def audit(db, user_id, action, details=""):
    db.add(AuditLog(user_id=user_id, action=action, details=str(details)[:2000]))

def get_user_settings(db, user_id):
    row=db.query(UserSettings).filter(UserSettings.user_id==user_id).first()
    if not row:
        row=UserSettings(user_id=user_id, capital=dict(DEFAULT_CAPITAL), risk=dict(DEFAULT_STRATEGY_CONFIG), alert_prefs={"email_enabled":False,"sound_critical":True,"browser_enabled":True,"categories":["CRITICAL","HIGH","MEDIUM","LOW"]})
        db.add(row); db.commit(); db.refresh(row)
    # merge defaults for forward compat
    cap={**DEFAULT_CAPITAL, **(row.capital or {})}
    risk={**DEFAULT_STRATEGY_CONFIG, **(row.risk or {})}
    prefs=row.alert_prefs or {"email_enabled":False,"sound_critical":True,"browser_enabled":True,"categories":["CRITICAL","HIGH","MEDIUM","LOW"]}
    return row, cap, risk, prefs

def kill_switch(db):
    row=db.query(GlobalSetting).filter(GlobalSetting.key=="kill_switch").first()
    if not row: return {"enabled":False}
    return row.value or {"enabled":False}

def set_kill_switch(db, val, user_id):
    row=db.query(GlobalSetting).filter(GlobalSetting.key=="kill_switch").first()
    if not row: row=GlobalSetting(key="kill_switch", value=val); db.add(row)
    else: row.value=val
    audit(db,user_id,"KILL_SWITCH_TOGGLE", json.dumps(val)); db.commit()

EMAIL_RE=re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
def get_current(request: Request, sp_session: Optional[str]=Cookie(None), db: Session=Depends(get_db)):
    if not sp_session: raise HTTPException(401,"Not authenticated")
    th=token_hash(sp_session)
    sess=db.query(SessionRow).filter(SessionRow.token_hash==th).first()
    if not sess: raise HTTPException(401,"Invalid session")
    exp=sess.expires_at
    if exp and exp.tzinfo is None: exp=exp.replace(tzinfo=timezone.utc)
    if exp and exp<now(): raise HTTPException(401,"Session expired")
    user=db.query(User).filter(User.id==sess.user_id).first()
    if not user: raise HTTPException(401,"User not found")
    request.state.session=sess; request.state.user=user
    return user

def require_csrf(request: Request, x_csrf_token: Optional[str]=Header(None, alias="X-CSRF-Token")):
    sess=getattr(request.state,"session",None)
    if not sess or not secure_compare(x_csrf_token or "", sess.csrf_token):
        raise HTTPException(403,"CSRF token missing or invalid")
    return True

def auth_csrf(user=Depends(get_current), _=Depends(require_csrf)): return user

def provider_bars(symbol, days=None):
    days=days or settings.max_bars
    p=get_provider()
    try:
        bars=p.history(symbol, days)
        STATS["last_provider_update"]=datetime.now(timezone.utc).isoformat()
        return bars
    except ProviderUnavailable as e:
        STATS["provider_errors"]+=1
        raise HTTPException(503, f"DATA UNAVAILABLE: {e}. Source: {provider_info()['source']}. No simulated live data is substituted.")
    except Exception as e:
        STATS["provider_errors"]+=1
        raise HTTPException(503, f"DATA UNAVAILABLE: provider error: {e}")

def sector_strength_from_cache(sector):
    vals=[r["score"] for r in LAST_SCAN["results"] if r.get("sector")==sector]
    return round(sum(vals)/len(vals),1) if vals else 50.0

def public_analysis(a):
    return {k:v for k,v in a.items() if not k.startswith("_")}

def analyze_symbol(symbol, db=None, user_capital=None, user_risk=None):
    symbol=symbol.upper().replace(".NS","").replace(".BO","")
    meta=UNIVERSE_MAP.get(symbol)
    if symbol not in ("^NSEI","^NSEMD") and not meta:
        raise HTTPException(404, f"Symbol {symbol} not in configured universe. Configure a live provider / expand universe.")
    bars=provider_bars(symbol)
    cache_key=(symbol, bars[-1].date.isoformat() if bars else "", len(bars), settings.market_provider)
    if cache_key in ANALYSIS_CACHE:
        STATS["cache_hits"]+=1
        cached=ANALYSIS_CACHE[cache_key]
        # recompute evaluation cheaply from cached analysis copy is fine; return copy
        result=json.loads(json.dumps(cached))
        return result, bars
    STATS["cache_misses"]+=1
    bench=None; bench500=None
    try:
        bench=provider_bars("^NSEI",400); bench500=provider_bars("^NSEMD",400)
    except HTTPException:
        bench=None
    sector=meta["sector"] if meta else "Index"
    a=analyze(symbol, bars, bench, bench500, sector_strength=sector_strength_from_cache(sector))
    ev=evaluate_strategies(symbol, bars, a, user_risk)
    # sizing example with current capital if supplied
    sizing=None
    if user_capital and ev.get("stop_loss") and ev.get("current_price"):
        sizing=compute_sizing(equity=user_capital.get("virtual_balance",10000), available_cash=user_capital.get("available_cash",10000),
            entry_price=ev["current_price"], stop_loss=ev["stop_loss"], risk_pct=user_capital.get("risk_per_trade_pct",0.5),
            max_position_pct=user_capital.get("max_position_pct",10), cost_pct=user_capital.get("transaction_cost_pct",0.1), slippage_pct=user_capital.get("slippage_pct",0.05))
    payload={"symbol":symbol,"name":meta["name"] if meta else symbol,"sector":sector,"exchange":meta["exchange"] if meta else "INDEX",
             "score":a.get("score"),"classification":a.get("classification"),"breakdown":a.get("breakdown",[]),
             "indicators":a.get("indicators",{}),"market_regime":a.get("market_regime"),"data_quality":a.get("data_quality"),
             "evaluation":ev,"sizing_example":sizing,"provider":provider_info(),
             "bars":[{"date":b.date.isoformat(),"open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume":b.volume} for b in bars[-settings.max_bars:]],
             "status":ev.get("status")}
    # cache bounded: clear if >300
    if len(ANALYSIS_CACHE)>300: ANALYSIS_CACHE.clear()
    ANALYSIS_CACHE[cache_key]=json.loads(json.dumps(payload))
    return payload, bars

def sessions_since(dt):
    if not dt: return 0
    if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
    days=(now().date()-dt.date()).days
    return max(0,int(days*5/7))

def position_exit_alerts(pos_row, user_risk):
    symbol=pos_row.symbol
    try:
        bars=provider_bars(symbol)
    except HTTPException:
        return [], None, None
    meta=UNIVERSE_MAP.get(symbol,{})
    analysis_raw=analyze(symbol,bars,None,None)
    pos={"entry_price":pos_row.entry_price,"avg_price":pos_row.avg_price,"stop_loss":pos_row.stop_loss,"target":pos_row.target,"trailing_stop":pos_row.trailing_stop,"quantity":pos_row.quantity,"sessions_held":sessions_since(pos_row.opened_at),"partial_done":pos_row.partial_done}
    alerts=evaluate_exits(pos,bars,analysis_raw,user_risk)
    trailing=updated_trailing(pos,bars,analysis_raw,user_risk)
    return alerts, bars, trailing

def invested_amount(db,user_id):
    rows=db.query(Position).filter(Position.user_id==user_id, Position.status=="OPEN").all()
    return sum(Decimal(str(r.quantity))*Decimal(str(r.avg_price)) for r in rows)

def realized_total(db,user_id):
    return Decimal(str(db.query(func.coalesce(func.sum(Transaction.realized_pnl),0)).filter(Transaction.user_id==user_id).scalar() or 0))

def create_notification(db,user_id,cat,ntype,symbol,title,message,price=None,trigger=None,pnl=None,action="",link="",dedup_hours=4):
    dedup=f"{user_id}:{symbol}:{ntype}:{trigger}:{title}"
    cutoff=now()-timedelta(hours=dedup_hours)
    existing=db.query(Notification).filter(Notification.user_id==user_id, Notification.dedup_key==dedup, Notification.created_at>=cutoff).first()
    if existing: return existing, False
    freshness=f"{provider_info()['mode']} • {provider_info()['source']} • last update {STATS.get('last_provider_update') or 'n/a'}"
    n=Notification(user_id=user_id,category=cat,ntype=ntype,symbol=symbol,title=title,message=message,price=price,trigger_level=trigger,pnl=pnl,action=action,link=link,dedup_key=dedup,delivery_status="in_app",data_freshness=freshness)
    db.add(n); db.flush()
    # optional email for CRITICAL if configured
    _,_,_,prefs=get_user_settings(db,user_id)
    if cat=="CRITICAL" and prefs.get("email_enabled") and settings.smtp_host and settings.smtp_to:
        try:
            msg=EmailMessage(); msg["Subject"]=f"[StockPilot AI] {title}"; msg["From"]=settings.smtp_from or settings.smtp_user; msg["To"]=settings.smtp_to
            msg.set_content(f"{title}\n\n{message}\n\nAction: {action}\nPrice: {price}\nFreshness: {freshness}")
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as s:
                s.starttls()
                if settings.smtp_user: s.login(settings.smtp_user, settings.smtp_password)
                s.send_message(msg)
            n.delivery_status="in_app+email_sent"
        except Exception as e:
            n.delivery_status=f"in_app+email_failed:{str(e)[:80]}"
    db.commit(); db.refresh(n)
    return n, True

# ---------- schemas ----------
class RegisterIn(BaseModel):
    email: str; password: str
    @field_validator("email")
    @classmethod
    def v_email(cls,v):
        if not EMAIL_RE.match(v): raise ValueError("invalid email")
        return v.lower().strip()
    @field_validator("password")
    @classmethod
    def v_pw(cls,v):
        if len(v)<10: raise ValueError("password must be at least 10 characters")
        return v

class LoginIn(BaseModel):
    email: str; password: str

class ForgotPasswordIn(BaseModel):
    email: str

class ResetPasswordIn(BaseModel):
    token: str
    new_password: str
    @field_validator("new_password")
    @classmethod
    def v_pw(cls,v):
        if len(v)<10: raise ValueError("password must be at least 10 characters")
        return v

class CapitalIn(BaseModel):
    virtual_balance: Optional[float]=None; real_money_planning_budget: Optional[float]=None; available_cash: Optional[float]=None
    risk_per_trade_pct: Optional[float]=None; max_position_pct: Optional[float]=None; max_sector_pct: Optional[float]=None
    max_portfolio_exposure_pct: Optional[float]=None; min_cash_reserve_pct: Optional[float]=None; max_open_positions: Optional[int]=None
    max_aggregate_open_risk_pct: Optional[float]=None; transaction_cost_pct: Optional[float]=None; slippage_pct: Optional[float]=None
    strategy_config: Optional[dict]=None

class ProposalIn(BaseModel):
    symbol: str; side: str="BUY"; strategy: Optional[str]=None; quantity: Optional[int]=None

class ApproveIn(BaseModel):
    idempotency_key: str

class BacktestIn(BaseModel):
    symbol: str; capital: float=100000; strategy: Optional[str]=None

class ExplainIn(BaseModel):
    symbol: str; alert_type: Optional[str]=None

class KillIn(BaseModel):
    enabled: bool; reason: str=""

class PrefsIn(BaseModel):
    email_enabled: Optional[bool]=None; sound_critical: Optional[bool]=None; browser_enabled: Optional[bool]=None; categories: Optional[list]=None

class ScanIn(BaseModel):
    limit: int=50; offset: int=0

# ---------- lifecycle / scheduler ----------
@app.on_event("startup")
def startup():
    init_db()
    if settings.scheduler_enabled:
        async def loop():
            STATS["active_tasks"]+=1
            last=0
            try:
                while True:
                    await asyncio.sleep(60)
                    interval={"low":300,"balanced":180,"performance":60}[settings.resource_mode]
                    if time.time()-last<interval: continue
                    last=time.time()
                    db=SessionLocal()
                    try:
                        users=db.query(User).all()
                        for u in users:
                            evaluate_alerts_for_user(db,u.id,commit_each=True)
                    except Exception:
                        pass
                    finally: db.close()
            except asyncio.CancelledError:
                pass
            finally: STATS["active_tasks"]=max(0,STATS["active_tasks"]-1)
        app.state.scheduler=asyncio.create_task(loop())

@app.on_event("shutdown")
async def shutdown():
    t=getattr(app.state,"scheduler",None)
    if t: t.cancel()

# ---------- public ----------
@app.get("/api/health")
def health():
    pi=provider_info()
    return {"status":"ok","provider":pi,"resource_mode":settings.resource_mode,"kill_switch_note":"check authenticated /api/system for state"}

@app.get("/api/auth/status")
def auth_status(db: Session=Depends(get_db)):
    users=db.query(User).count()
    return {"users_exist":users>0,"registration_open": bool(settings.allow_registration or users==0),"allow_registration_env":settings.allow_registration}

# ---------- auth ----------
@app.post("/api/auth/register")
def register(body: RegisterIn, request: Request, db: Session=Depends(get_db)):
    users=db.query(User).count()
    if users>0 and not settings.allow_registration:
        raise HTTPException(403,"Public registration is disabled. Owner account already exists; use CLI create-owner for additional accounts or set ALLOW_REGISTRATION=true intentionally.")
    if db.query(User).filter(User.email==body.email).first(): raise HTTPException(409,"Email already registered")
    u=User(email=body.email, password_hash=hash_password(body.password)); db.add(u); db.flush()
    get_user_settings(db,u.id)
    audit(db,u.id,"REGISTER",body.email); db.commit()
    return {"id":u.id,"email":u.email,"message":"Owner account created. Log in next."}

@app.post("/api/auth/forgot-password")
def forgot_password(body: ForgotPasswordIn, db: Session=Depends(get_db)):
    email=body.email.lower().strip()
    user=db.query(User).filter(User.email==email).first()
    response={"ok":True,"message":"If that account exists, password reset instructions have been sent."}
    if not user:
        return response

    token=make_password_reset_token(user.id)
    if settings.smtp_host:
        try:
            msg=EmailMessage()
            msg["Subject"]="StockPilot AI password reset"
            msg["From"]=settings.smtp_from or settings.smtp_user
            msg["To"]=user.email
            msg.set_content(f"Use this password reset token in StockPilot AI:\n\n{token}\n\nThis token expires in 15 minutes.")
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
                smtp.starttls()
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password)
                smtp.send_message(msg)
            audit(db,user.id,"PASSWORD_RESET_REQUESTED","email sent"); db.commit()
        except Exception as e:
            audit(db,user.id,"PASSWORD_RESET_REQUEST_FAILED",str(e)[:200]); db.commit()
            if settings.is_production:
                return response
    else:
        audit(db,user.id,"PASSWORD_RESET_REQUESTED","smtp not configured"); db.commit()

    if not settings.is_production and not settings.smtp_host:
        response["development_reset_token"]=token
    return response

@app.post("/api/auth/reset-password")
def reset_password(body: ResetPasswordIn, db: Session=Depends(get_db)):
    user_id=parse_password_reset_token(body.token)
    if user_id is None:
        raise HTTPException(400,"Reset token is invalid or has expired")
    user=db.query(User).filter(User.id==user_id).first()
    if not user:
        raise HTTPException(400,"Reset token is invalid")
    user.password_hash=hash_password(body.new_password)
    db.query(SessionRow).filter(SessionRow.user_id==user.id).delete()
    audit(db,user.id,"PASSWORD_RESET","all sessions invalidated"); db.commit()
    return {"ok":True,"message":"Password reset successfully. Please log in with your new password."}

@app.post("/api/auth/login")
def login(body: LoginIn, request: Request, response: JSONResponse, db: Session=Depends(get_db)):
    ip=request.client.host if request.client else "unknown"
    nowt=time.time(); attempts=[t for t in LOGIN_ATTEMPTS[ip] if nowt-t<60]; LOGIN_ATTEMPTS[ip]=attempts
    if len(attempts)>=5: raise HTTPException(429,"Too many login attempts. Try again in a minute.")
    user=db.query(User).filter(User.email==body.email.lower().strip()).first()
    if not user or not verify_password(body.password,user.password_hash):
        LOGIN_ATTEMPTS[ip].append(nowt); raise HTTPException(401,"Invalid credentials")
    if needs_rehash(user.password_hash):
        user.password_hash=hash_password(body.password)
    db.commit()
    if getattr(user,"mfa_enabled",False):
        audit(db,user.id,"LOGIN_MFA_CHALLENGE",ip); db.commit()
        return {"mfa_required":True,"mfa_challenge":make_mfa_challenge(user.id),"message":"Password accepted. Enter your authenticator (TOTP) or a backup code to finish logging in."}
    return _session_response(db,user,ip,"LOGIN")

def _session_response(db,user,ip,action="LOGIN"):
    tok=new_token(); csrf=new_csrf(); sid=token_hash(tok)
    sess=SessionRow(id=sid,user_id=user.id,token_hash=token_hash(tok),csrf_token=csrf,expires_at=now()+timedelta(days=7))
    db.add(sess); audit(db,user.id,action,ip); db.commit()
    resp=JSONResponse({"user":user.to_dict(),"csrf_token":csrf})
    resp.set_cookie("sp_session",tok,httponly=True,samesite="lax",secure=settings.cookie_secure,path="/",max_age=7*24*3600)
    resp.set_cookie("sp_csrf",csrf,httponly=False,samesite="lax",secure=settings.cookie_secure,path="/",max_age=7*24*3600)
    return resp

class MfaVerifyIn(BaseModel):
    challenge: str; code: str

class MfaCodeIn(BaseModel):
    code: str

class MfaDisableIn(BaseModel):
    password: str; code: str

def _check_mfa_code(user, code):
    """Returns True if TOTP or unused backup code matches; consumes backup code on use."""
    if user.totp_secret_enc and verify_totp(decrypt_secret(user.totp_secret_enc), code): return True
    hashes=list(user.mfa_backup_hashes or [])
    if verify_backup_code(code, hashes):
        user.mfa_backup_hashes=[h for h in hashes if h!=backup_code_hash(code)]
        return True
    return False

@app.post("/api/auth/mfa/verify")
def mfa_verify(body: MfaVerifyIn, request: Request, db: Session=Depends(get_db)):
    ip=request.client.host if request.client else "unknown"
    nowt=time.time(); attempts=[t for t in LOGIN_ATTEMPTS[ip] if nowt-t<60]; LOGIN_ATTEMPTS[ip]=attempts
    if len(attempts)>=5: raise HTTPException(429,"Too many attempts. Try again in a minute.")
    uid=parse_mfa_challenge(body.challenge)
    if uid is None: raise HTTPException(401,"MFA challenge invalid or expired — log in again.")
    user=db.query(User).filter(User.id==uid).first()
    if not user or not user.mfa_enabled or not _check_mfa_code(user, body.code):
        LOGIN_ATTEMPTS[ip].append(nowt); raise HTTPException(401,"Invalid authenticator or backup code")
    return _session_response(db,user,ip,"LOGIN_MFA")

@app.get("/api/auth/mfa/status")
def mfa_status(user=Depends(get_current)):
    return {"mfa_enabled":bool(user.mfa_enabled),"backup_codes_remaining":len(user.mfa_backup_hashes or [])}

@app.post("/api/auth/mfa/setup")
def mfa_setup(user=Depends(auth_csrf), db: Session=Depends(get_db)):
    if user.mfa_enabled: raise HTTPException(409,"MFA already enabled. Disable it first to reset.")
    secret=generate_totp_secret()
    user.totp_pending_enc=encrypt_secret(secret); audit(db,user.id,"MFA_SETUP_START",""); db.commit()
    return {"secret":secret,"otpauth_url":otpauth_url(secret,user.email),
            "instructions":"Add this secret (or scan the otpauth URL in your authenticator app: Google Authenticator / Authy / 1Password / KeePass). Then confirm with a 6-digit code to enable MFA. Store backup codes offline when shown."}

@app.post("/api/auth/mfa/enable")
def mfa_enable(body: MfaCodeIn, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    if not user.totp_pending_enc: raise HTTPException(409,"No pending MFA setup — restart setup first.")
    secret=decrypt_secret(user.totp_pending_enc)
    if not verify_totp(secret, body.code): raise HTTPException(401,"That code doesn't match. Check the authenticator time/clock sync.")
    user.totp_secret_enc=user.totp_pending_enc; user.totp_pending_enc=None; user.mfa_enabled=True
    codes=generate_backup_codes(); user.mfa_backup_hashes=[backup_code_hash(c) for c in codes]
    audit(db,user.id,"MFA_ENABLED",""); db.commit()
    return {"mfa_enabled":True,"backup_codes":codes,"warning":"Show these backup codes ONCE. Store them offline (password manager / printed). Each works once if you lose your authenticator."}

@app.post("/api/auth/mfa/disable")
def mfa_disable(body: MfaDisableIn, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    if not user.mfa_enabled: raise HTTPException(409,"MFA is not enabled.")
    if not verify_password(body.password,user.password_hash): raise HTTPException(401,"Password incorrect")
    if not _check_mfa_code(user, body.code): raise HTTPException(401,"Invalid authenticator or backup code")
    user.mfa_enabled=False; user.totp_secret_enc=None; user.totp_pending_enc=None; user.mfa_backup_hashes=[]
    audit(db,user.id,"MFA_DISABLED",""); db.commit()
    return {"mfa_enabled":False}

@app.post("/api/auth/logout")
def logout(request: Request, user=Depends(get_current), db: Session=Depends(get_db)):
    sess=getattr(request.state,"session",None)
    if sess: db.delete(sess); audit(db,user.id,"LOGOUT",""); db.commit()
    resp=JSONResponse({"ok":True}); resp.delete_cookie("sp_session",path="/"); resp.delete_cookie("sp_csrf",path="/")
    return resp

class ChangePwIn(BaseModel):
    current_password: str; new_password: str
    @field_validator("new_password")
    @classmethod
    def v_pw(cls,v):
        if len(v)<10: raise ValueError("new password must be at least 10 characters")
        return v

@app.post("/api/auth/change-password")
def change_password(body: ChangePwIn, request: Request, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    if not verify_password(body.current_password,user.password_hash): raise HTTPException(401,"Current password incorrect")
    if body.new_password==body.current_password: raise HTTPException(422,"New password must differ from current password")
    user.password_hash=hash_password(body.new_password)
    # invalidate all OTHER sessions (keep the current one)
    cur=getattr(request.state,"session",None)
    if cur:
        db.query(SessionRow).filter(SessionRow.user_id==user.id, SessionRow.token_hash!=cur.token_hash).delete()
    audit(db,user.id,"PASSWORD_CHANGED","other sessions invalidated"); db.commit()
    return {"ok":True,"message":"Password changed. Other sessions were signed out."}

@app.get("/api/auth/me")
def me(user=Depends(get_current), request: Request=None):
    sess=getattr(request.state,"session",None) if request else None
    return {"user":user.to_dict(),"csrf_token":sess.csrf_token if sess else None}

# ---------- capital / settings ----------
@app.get("/api/capital")
def get_capital(user=Depends(get_current), db: Session=Depends(get_db)):
    _,cap,risk,_=get_user_settings(db,user.id)
    positions=db.query(Position).filter(Position.user_id==user.id,Position.status=="OPEN").all()
    invested=sum(float(p.quantity)*float(p.avg_price) for p in positions)
    return {"capital":cap,"strategy_config":risk,"computed":{"invested_at_cost":round(invested,2),"open_positions":len(positions),"realized_pnl":float(realized_total(db,user.id)),"kill_switch":kill_switch(db)}}

@app.put("/api/capital")
def update_capital(body: CapitalIn, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    row,cap,risk,prefs=get_user_settings(db,user.id)
    data=body.model_dump(exclude_none=True)
    strat=data.pop("strategy_config",None)
    old_virtual=float(cap.get("virtual_balance",10000))
    for k,v in data.items(): cap[k]=v
    cap["mode"]="PAPER"
    errors=validate_capital(cap)
    # hard errors except the reserve+exposure consistency warning is enforced as error to keep settings coherent
    if errors: raise HTTPException(422, "; ".join(errors))
    if "virtual_balance" in data and float(data["virtual_balance"])!=old_virtual:
        # adapt available cash preserving invested-at-cost and realized
        inv=float(invested_amount(db,user.id)); real=float(realized_total(db,user.id))
        cap["available_cash"]=round(max(0.0, float(cap["virtual_balance"])-inv+real),2)
    if cap.get("available_cash") is not None and float(cap["available_cash"])<0: raise HTTPException(422,"available_cash cannot be negative")
    row.capital=cap
    if strat is not None:
        merged={**risk, **strat}; row.risk=merged; risk=merged
    row.updated_at=now(); audit(db,user.id,"CAPITAL_UPDATE",json.dumps(data)); db.commit()
    return {"capital":cap,"strategy_config":risk}

@app.post("/api/settings/market-data/test")
def market_data_test(symbol: str = "RELIANCE", user=Depends(auth_csrf)):
    """Probe the configured provider once. Returns the real quote (or its delay note) or 503 — never demo-substituted."""
    from .providers import get_provider as _gp, ProviderUnavailable as _PU
    try:
        q=_gp().quote(symbol.upper())
        STATS["last_provider_update"]=datetime.now(timezone.utc).isoformat()
        return {"ok":True,"symbol":q.symbol,"price":q.price,"prev_close":q.prev_close,"timestamp":q.timestamp,"source":q.source,"delay_note":q.delay_note,"provider":provider_info()}
    except _PU as e:
        STATS["provider_errors"]+=1
        raise HTTPException(503,f"Provider test FAILED (no fallback data served): {e}. Check MARKET_PROVIDER / MARKET_PROVIDER_BASE_URL / MARKET_PROVIDER_API_KEY and provider status.")
    except Exception as e:
        STATS["provider_errors"]+=1
        raise HTTPException(503,f"Provider test FAILED: {e}")

@app.get("/api/settings/market-data")
def market_settings(user=Depends(get_current)):
    pi=provider_info()
    return {**pi,"resource_mode":settings.resource_mode,"max_bars":settings.max_bars,"concurrency":settings.concurrency,
            "universe_size":len(UNIVERSE_MAP),"note":"Live mode requires MARKET_PROVIDER=http, MARKET_PROVIDER_BASE_URL and MARKET_PROVIDER_API_KEY for a legitimate provider you have rights to use. Demo mode is never presented as live.",
            "supports":{"history":True,"quote":pi["source"]!="","benchmarks":["^NSEI","^NSEMD"] if pi["is_demo"] else ["provider-dependent"]}}

@app.get("/api/system")
def system(user=Depends(get_current), db: Session=Depends(get_db)):
    lats=list(STATS["latencies"])
    mem=None; cpu=None
    try:
        import psutil  # optional, not required
        p=psutil.Process(); mem={"rss_mb":round(p.memory_info().rss/1024/1024,1)}; cpu=round(p.cpu_percent(interval=0),1)
    except Exception:
        try:
            import resource
            mem={"max_rss_note":"psutil not installed; see /proc or task manager"}
        except Exception: mem=None
    return {"resource_mode":settings.resource_mode,"requests":STATS["requests"],"avg_latency_ms":round(sum(lats)/len(lats),1) if lats else 0,
            "p95_latency_ms":round(sorted(lats)[int(len(lats)*0.95)-1],1) if lats else 0,"cache":{"hits":STATS["cache_hits"],"misses":STATS["cache_misses"],"hit_rate": round(STATS["cache_hits"]/(STATS["cache_hits"]+STATS["cache_misses"])*100,1) if (STATS["cache_hits"]+STATS["cache_misses"]) else 0},
            "active_tasks":STATS["active_tasks"],"memory":mem,"cpu_percent":cpu,"last_provider_update":STATS["last_provider_update"],"provider_errors":STATS["provider_errors"],
            "kill_switch":kill_switch(db),"last_scan_at":LAST_SCAN["at"]}

@app.post("/api/system/kill-switch")
def toggle_kill(body: KillIn, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    val={"enabled":body.enabled,"reason":body.reason,"updated_by":user.id,"updated_at":now().isoformat()}
    set_kill_switch(db,val,user.id); return val

# ---------- universe / stocks ----------
@app.get("/api/universe")
def universe(q: Optional[str]=None, limit: int=Query(100,le=500), offset: int=0, user=Depends(get_current)):
    items=list(UNIVERSE_MAP.values())
    if q:
        ql=q.lower(); items=[x for x in items if ql in x["symbol"].lower() or ql in x["name"].lower()]
    total=len(items); page=items[offset:offset+limit]
    return {"total":total,"items":page,"provider":provider_info(),"note":"Configured liquid universe; not a claim of covering every NSE/BSE listing."}

@app.get("/api/stocks/{symbol}")
def stock_detail(symbol: str, user=Depends(get_current), db: Session=Depends(get_db)):
    _,cap,risk,_=get_user_settings(db,user.id)
    payload,_bars=analyze_symbol(symbol,db,cap,risk)
    # position context
    pos=db.query(Position).filter(Position.user_id==user.id,Position.symbol==symbol.upper(),Position.status=="OPEN").first()
    ctx=None
    if pos:
        alerts,_,trailing=position_exit_alerts(pos,risk)
        ctx={"position":{"id":pos.id,"quantity":pos.quantity,"avg_price":pos.avg_price,"entry_price":pos.entry_price,"stop_loss":pos.stop_loss,"target":pos.target,"trailing_stop":pos.trailing_stop,"sessions_held":sessions_since(pos.opened_at)},"exit_alerts":alerts,"suggested_trailing_stop":trailing}
        if alerts and alerts[0]["category"]=="CRITICAL":
            payload["evaluation"]={**payload["evaluation"],"position_status":"SELL_CANDIDATE"}
    payload["position_context"]=ctx
    payload["kill_switch"]=kill_switch(db)
    return payload

@app.post("/api/stocks/{symbol}/watch")
def watch(symbol: str, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    sym=symbol.upper()
    if sym not in UNIVERSE_MAP: raise HTTPException(404,"Symbol not in universe")
    ex=db.query(Watchlist).filter(Watchlist.user_id==user.id,Watchlist.symbol==sym).first()
    if not ex: db.add(Watchlist(user_id=user.id,symbol=sym)); db.commit()
    return {"ok":True,"symbol":sym}

@app.delete("/api/stocks/{symbol}/watch")
def unwatch(symbol: str, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    db.query(Watchlist).filter(Watchlist.user_id==user.id,Watchlist.symbol==symbol.upper()).delete(); db.commit(); return {"ok":True}

@app.get("/api/watchlist")
def watchlist(user=Depends(get_current), db: Session=Depends(get_db)):
    rows=db.query(Watchlist).filter(Watchlist.user_id==user.id).all()
    out=[]
    for r in rows:
        try:
            payload,_=analyze_symbol(r.symbol,db)
            out.append({"symbol":r.symbol,"name":payload["name"],"sector":payload["sector"],"score":payload["score"],"status":payload["evaluation"]["status"],"price":payload["indicators"].get("price")})
        except HTTPException as e:
            out.append({"symbol":r.symbol,"error":str(e.detail)})
    return {"items":out}

# ---------- scanner ----------
@app.post("/api/scanner/run")
def scanner_run(body: ScanIn, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    _,cap,risk,_=get_user_settings(db,user.id)
    symbols=list(UNIVERSE_MAP.keys())[body.offset:body.offset+min(body.limit, settings.concurrency*50 if settings.resource_mode=="low" else body.limit)]
    # low mode caps a single run to 50 symbols to stay responsive; paginate via offset
    if settings.resource_mode=="low": symbols=list(UNIVERSE_MAP.keys())[body.offset:body.offset+min(body.limit,50)]
    results=[]
    for sym in symbols:
        try:
            payload,_=analyze_symbol(sym,db,cap,risk)
            ev=payload["evaluation"]
            results.append({"symbol":sym,"name":payload["name"],"sector":payload["sector"],"score":payload["score"],"classification":payload["classification"],
                            "status":ev["status"],"strategy":ev["strategy"],"price":payload["indicators"].get("price"),
                            "entry_trigger":ev.get("entry_trigger"),"stop_loss":ev.get("stop_loss"),"target":ev.get("target"),"risk_reward":ev.get("risk_reward"),
                            "volume_ratio":payload["indicators"].get("volume_ratio"),"rsi":payload["indicators"].get("rsi14")})
        except HTTPException:
            continue
    results.sort(key=lambda x: x["score"] or 0, reverse=True)
    LAST_SCAN["at"]=now().isoformat(); LAST_SCAN["results"]=results
    audit(db,user.id,"SCAN_RUN",f"{len(results)} symbols offset={body.offset}")
    db.commit()
    return {"at":LAST_SCAN["at"],"count":len(results),"results":results,"provider":provider_info(),"note":"Scheduled/manual scan only — no continuous full-universe scanning."}

@app.get("/api/scanner/results")
def scanner_results(user=Depends(get_current)):
    return {"at":LAST_SCAN["at"],"count":len(LAST_SCAN["results"]),"results":LAST_SCAN["results"],"provider":provider_info()}

@app.get("/api/opportunities")
def opportunities(kind: str="buy", user=Depends(get_current), db: Session=Depends(get_db)):
    # Uses last scan if available else triggers a bounded scan of first 50
    results=LAST_SCAN["results"]
    if not results:
        # bounded inline scan
        _,cap,risk,_=get_user_settings(db,user.id)
        results=[]
        for sym in list(UNIVERSE_MAP.keys())[:50]:
            try:
                payload,_=analyze_symbol(sym,db,cap,risk); ev=payload["evaluation"]
                results.append({"symbol":sym,"name":payload["name"],"sector":payload["sector"],"score":payload["score"],"status":ev["status"],"strategy":ev["strategy"],"price":payload["indicators"].get("price"),"entry_trigger":ev.get("entry_trigger"),"stop_loss":ev.get("stop_loss"),"target":ev.get("target"),"risk_reward":ev.get("risk_reward")})
            except HTTPException: continue
        results.sort(key=lambda x:x["score"] or 0,reverse=True); LAST_SCAN["results"]=results; LAST_SCAN["at"]=now().isoformat()
    if kind=="buy": items=[r for r in results if r["status"]=="BUY_CANDIDATE"]
    elif kind=="wait": items=[r for r in results if r["status"]=="WAIT_FOR_ENTRY"]
    else: items=results
    return {"kind":kind,"items":items,"count":len(items),"provider":provider_info(),"at":LAST_SCAN["at"]}

# ---------- portfolio ----------
@app.get("/api/portfolio")
def portfolio(user=Depends(get_current), db: Session=Depends(get_db)):
    _,cap,risk,_=get_user_settings(db,user.id)
    rows=db.query(Position).filter(Position.user_id==user.id,Position.status=="OPEN").all()
    out=[]; invested=0.0; current=0.0; open_risk=0.0; sector_exp=defaultdict(float)
    for r in rows:
        try: bars=provider_bars(r.symbol); price=bars[-1].close
        except HTTPException: price=r.avg_price
        val=price*r.quantity; inv=r.avg_price*r.quantity; invested+=inv; current+=val; sector_exp[r.sector]+=val
        risk_amt=max(0.0,(r.avg_price-(r.stop_loss or r.avg_price)))*r.quantity; open_risk+=risk_amt
        pnl=val-inv
        alerts,_,trailing=position_exit_alerts(r,risk) if bars else ([],None,r.trailing_stop)
        out.append({"id":r.id,"symbol":r.symbol,"name":r.name,"sector":r.sector,"quantity":r.quantity,"avg_price":r.avg_price,"entry_price":r.entry_price,
                    "current_price":round(price,2),"invested":round(inv,2),"current_value":round(val,2),"unrealized_pnl":round(pnl,2),
                    "return_pct":round(pnl/inv*100,2) if inv else 0,"stop_loss":r.stop_loss,"target":r.target,"trailing_stop":r.trailing_stop,"suggested_trailing":trailing,
                    "strategy":r.strategy,"sessions_held":sessions_since(r.opened_at),"open_risk":round(risk_amt,2),"exit_alerts":alerts,"opened_at":r.opened_at.isoformat()})
    equity=float(cap.get("available_cash",0))+current
    return {"positions":out,"summary":{"available_cash":cap.get("available_cash"),"invested_at_cost":round(invested,2),"current_value":round(current,2),
            "portfolio_value":round(equity,2),"unrealized_pnl":round(current-invested,2),"realized_pnl":float(realized_total(db,user.id)),
            "open_risk":round(open_risk,2),"open_risk_pct_equity":round(open_risk/equity*100,3) if equity else 0,"sector_exposure":{k:round(v,2) for k,v in sector_exp.items()},
            "max_open_positions":cap.get("max_open_positions"),"open_positions":len(out)},"provider":provider_info(),"kill_switch":kill_switch(db)}

@app.get("/api/transactions")
def transactions(limit:int=Query(50,le=200), offset:int=0, user=Depends(get_current), db: Session=Depends(get_db)):
    total=db.query(Transaction).filter(Transaction.user_id==user.id).count()
    rows=db.query(Transaction).filter(Transaction.user_id==user.id).order_by(desc(Transaction.created_at)).offset(offset).limit(limit).all()
    return {"total":total,"items":[r.to_dict() for r in rows]}

# ---------- proposals / approvals (paper only) ----------
def exposures(db,user_id):
    rows=db.query(Position).filter(Position.user_id==user_id,Position.status=="OPEN").all()
    invested=sum(Decimal(str(r.quantity))*Decimal(str(r.avg_price)) for r in rows)
    sector={}
    for r in rows: sector[r.sector]=sector.get(r.sector,Decimal("0"))+Decimal(str(r.quantity))*Decimal(str(r.avg_price))
    open_risk=sum((Decimal(str(r.avg_price))-Decimal(str(r.stop_loss or r.avg_price)))*r.quantity for r in rows if r.stop_loss)
    return {"invested":invested,"sector":sector,"open_risk":open_risk,"count":len(rows)}

@app.post("/api/proposals")
def create_proposal(body: ProposalIn, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    if kill_switch(db).get("enabled"): raise HTTPException(403,"KILL SWITCH ACTIVE: recommendations/trading actions are disabled.")
    _,cap,risk,_=get_user_settings(db,user.id)
    sym=body.symbol.upper()
    if body.side=="BUY":
        payload,bars=analyze_symbol(sym,db,cap,risk); ev=payload["evaluation"]
        strat=body.strategy or ev["strategy"]
        chosen=next((s for s in ev["strategies"] if s["strategy"]==strat), ev)
        if chosen["status"]!="BUY_CANDIDATE":
            raise HTTPException(409,f"Not a BUY CANDIDATE ({chosen['status']}). WAIT_FOR_ENTRY must never be presented as BUY. Trigger: {chosen.get('entry_trigger')}")
        exp=exposures(db,user.id)
        if exp["count"]>=int(cap.get("max_open_positions",5)): raise HTTPException(422,"Maximum open positions reached.")
        sector_exp=float(exp["sector"].get(payload["sector"],0))
        sizing=compute_sizing(equity=cap["virtual_balance"], available_cash=cap["available_cash"], entry_price=chosen["current_price"], stop_loss=chosen["stop_loss"],
            risk_pct=cap["risk_per_trade_pct"], max_position_pct=cap["max_position_pct"], sector_exposure=sector_exp, sector_limit_pct=cap["max_sector_pct"],
            portfolio_exposure=float(exp["invested"]), max_portfolio_exposure_pct=cap["max_portfolio_exposure_pct"], cost_pct=cap.get("transaction_cost_pct",0.1), slippage_pct=cap.get("slippage_pct",0.05))
        if not sizing["valid"]: raise HTTPException(422, sizing["reason"]+" | "+" ".join(sizing.get("explanation",[])))
        qty=body.quantity or sizing["quantity"]
        if qty!=sizing["quantity"]:
            # user-requested smaller qty allowed if <= computed
            if qty<1 or qty>sizing["quantity"]: raise HTTPException(422,"Requested quantity exceeds risk-capped quantity.")
            sizing={**sizing,"quantity":qty}
        payload_doc={"kind":"BUY","strategy":strat,"name":payload["name"],"sector":payload["sector"],"exchange":payload["exchange"],"order_type":"MARKET_PAPER",
                     "score":payload["score"],"reasons":chosen["reasons"],"risks":chosen["risks"],"sizing":sizing,"provider":payload["provider"],"market_regime":payload.get("market_regime")}
        p=Proposal(user_id=user.id,symbol=sym,side="BUY",quantity=qty,entry_price=float(chosen["current_price"]),stop_loss=float(chosen["stop_loss"]),target=float(chosen["target"]),payload=payload_doc,expires_at=now()+timedelta(minutes=15))
        db.add(p); audit(db,user.id,"PROPOSAL_CREATE_BUY",f"{sym} qty={qty}"); db.commit(); db.refresh(p); return p.to_dict()
    elif body.side=="SELL":
        pos=db.query(Position).filter(Position.user_id==user.id,Position.symbol==sym,Position.status=="OPEN").first()
        if not pos: raise HTTPException(404,"No open position to sell")
        qty=body.quantity or pos.quantity
        if qty<1 or qty>pos.quantity: raise HTTPException(422,"Sell quantity exceeds holding")
        bars=provider_bars(sym); price=bars[-1].close
        payload_doc={"kind":"SELL","name":pos.name,"sector":pos.sector,"avg_price":pos.avg_price,"estimated_pnl":round((price-pos.avg_price)*qty,2)}
        p=Proposal(user_id=user.id,symbol=sym,side="SELL",quantity=qty,entry_price=float(price),stop_loss=pos.stop_loss,target=pos.target,payload=payload_doc,expires_at=now()+timedelta(minutes=15))
        db.add(p); audit(db,user.id,"PROPOSAL_CREATE_SELL",f"{sym} qty={qty}"); db.commit(); db.refresh(p); return p.to_dict()
    raise HTTPException(422,"side must be BUY or SELL")

@app.get("/api/proposals")
def list_proposals(status: Optional[str]=None, user=Depends(get_current), db: Session=Depends(get_db)):
    q=db.query(Proposal).filter(Proposal.user_id==user.id)
    if status: q=q.filter(Proposal.status==status)
    rows=q.order_by(desc(Proposal.created_at)).limit(100).all()
    return {"items":[r.to_dict() for r in rows]}

@app.post("/api/proposals/{pid}/approve")
def approve_proposal(pid:int, body: ApproveIn, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    if kill_switch(db).get("enabled"): raise HTTPException(403,"KILL SWITCH ACTIVE")
    # idempotent replay
    existing=db.query(Transaction).filter(Transaction.idempotency_key==body.idempotency_key).first()
    if existing: return {"status":"EXECUTED_REPLAY","transaction":existing.to_dict()}
    p=db.query(Proposal).filter(Proposal.id==pid,Proposal.user_id==user.id).first()
    if not p: raise HTTPException(404,"Proposal not found")
    if p.status!="PENDING": raise HTTPException(409,f"Proposal status is {p.status} — material state change invalidates approval")
    exp=p.expires_at
    if exp and exp.tzinfo is None: exp=exp.replace(tzinfo=timezone.utc)
    if exp and exp<now():
        p.status="EXPIRED"; db.commit(); raise HTTPException(409,"Proposal expired — re-create from a fresh recommendation")
    _,cap,risk,_=get_user_settings(db,user.id)
    # revalidate
    try: bars=provider_bars(p.symbol); cur=bars[-1].close
    except HTTPException as e: raise e
    drift=abs(cur/p.entry_price-1)*100 if p.entry_price else 99
    if drift>1.0:
        p.status="INVALIDATED_PRICE_MOVED"; audit(db,user.id,"APPROVE_REJECTED_PRICE_DRIFT",f"{p.symbol} drift {drift:.2f}%"); db.commit()
        raise HTTPException(409,f"PRICE MOVED {drift:.2f}% since proposal — approval invalidated. Re-scan.")
    if p.side=="BUY":
        expd=exposures(db,user.id)
        if expd["count"]>=int(cap.get("max_open_positions",5)) and not db.query(Position).filter(Position.user_id==user.id,Position.symbol==p.symbol,Position.status=="OPEN").first():
            raise HTTPException(422,"Max open positions reached on revalidation")
        sector=p.payload.get("sector","") if p.payload else ""
        sizing=compute_sizing(equity=cap["virtual_balance"], available_cash=cap["available_cash"], entry_price=cur, stop_loss=p.stop_loss,
            risk_pct=cap["risk_per_trade_pct"], max_position_pct=cap["max_position_pct"], sector_exposure=float(expd["sector"].get(sector,0)), sector_limit_pct=cap["max_sector_pct"],
            portfolio_exposure=float(expd["invested"]), max_portfolio_exposure_pct=cap["max_portfolio_exposure_pct"], cost_pct=cap.get("transaction_cost_pct",0.1), slippage_pct=cap.get("slippage_pct",0.05))
        if not sizing["valid"] or sizing["quantity"]<p.quantity:
            p.status="INVALIDATED_RISK"; db.commit(); raise HTTPException(409,"Risk/cash revalidation failed — approval invalidated.")
        cost=cur*p.quantity*float(cap.get("transaction_cost_pct",0.1))/100
        total=cur*p.quantity+cost
        if total>float(cap["available_cash"]): raise HTTPException(422,"Insufficient available cash on revalidation")
        # execute paper
        cap["available_cash"]=round(float(cap["available_cash"])-total,2)
        row_settings,_,_,_=get_user_settings(db,user.id); row_settings.capital=cap
        pos=db.query(Position).filter(Position.user_id==user.id,Position.symbol==p.symbol,Position.status=="OPEN").first()
        if pos:
            new_qty=pos.quantity+p.quantity
            pos.avg_price=float((Decimal(str(pos.avg_price))*pos.quantity+Decimal(str(cur))*p.quantity)/Decimal(new_qty))
            pos.quantity=new_qty
        else:
            meta=UNIVERSE_MAP.get(p.symbol,{})
            db.add(Position(user_id=user.id,symbol=p.symbol,name=meta.get("name",""),sector=meta.get("sector",""),quantity=p.quantity,avg_price=cur,entry_price=cur,stop_loss=p.stop_loss,target=p.target,trailing_stop=p.stop_loss,strategy=(p.payload or {}).get("strategy","PULLBACK")))
        tx=Transaction(user_id=user.id,symbol=p.symbol,side="BUY",quantity=p.quantity,price=cur,amount=round(cur*p.quantity,2),cost=round(cost,2),proposal_id=p.id,idempotency_key=body.idempotency_key)
        db.add(tx); p.status="EXECUTED"; p.idempotency_key=body.idempotency_key; p.decided_at=now(); audit(db,user.id,"PAPER_BUY_EXECUTED",f"proposal {p.id} {p.symbol} x{p.quantity}@{cur}"); db.commit(); db.refresh(tx)
        return {"status":"EXECUTED","transaction":tx.to_dict(),"proposal":p.to_dict(),"note":"PAPER ledger only. No real-money order was sent."}
    else: # SELL
        pos=db.query(Position).filter(Position.user_id==user.id,Position.symbol==p.symbol,Position.status=="OPEN").first()
        if not pos or pos.quantity<p.quantity: raise HTTPException(422,"Position no longer sufficient on revalidation")
        cost=cur*p.quantity*float(cap.get("transaction_cost_pct",0.1))/100
        proceeds=cur*p.quantity-cost
        realized=(cur-pos.avg_price)*p.quantity-cost
        cap["available_cash"]=round(float(cap["available_cash"])+proceeds,2)
        row_settings,_,_,_=get_user_settings(db,user.id); row_settings.capital=cap
        if pos.quantity==p.quantity: pos.status="CLOSED"; db.delete(pos)
        else: pos.quantity-=p.quantity
        tx=Transaction(user_id=user.id,symbol=p.symbol,side="SELL",quantity=p.quantity,price=cur,amount=round(cur*p.quantity,2),cost=round(cost,2),realized_pnl=round(realized,2),proposal_id=p.id,idempotency_key=body.idempotency_key)
        db.add(tx); p.status="EXECUTED"; p.idempotency_key=body.idempotency_key; p.decided_at=now(); audit(db,user.id,"PAPER_SELL_EXECUTED",f"proposal {p.id} realized {realized:.2f}"); db.commit(); db.refresh(tx)
        return {"status":"EXECUTED","transaction":tx.to_dict(),"proposal":p.to_dict(),"note":"PAPER ledger only. No real-money order was sent."}

@app.post("/api/proposals/{pid}/reject")
def reject_proposal(pid:int, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    p=db.query(Proposal).filter(Proposal.id==pid,Proposal.user_id==user.id).first()
    if not p: raise HTTPException(404,"Not found")
    if p.status!="PENDING": raise HTTPException(409,"Already decided")
    p.status="REJECTED"; p.decided_at=now(); audit(db,user.id,"PROPOSAL_REJECT",str(pid)); db.commit(); return p.to_dict()

# ---------- alerts / notifications ----------
def evaluate_alerts_for_user(db,user_id,commit_each=False):
    created=[]
    _,cap,risk,prefs=get_user_settings(db,user_id)
    positions=db.query(Position).filter(Position.user_id==user_id,Position.status=="OPEN").all()
    for pos in positions:
        try: alerts,bars,trailing=position_exit_alerts(pos,risk)
        except HTTPException:
            alerts,bars,trailing=[],None,None
        if not bars:
            # provider_bars failure is swallowed by position_exit_alerts as ([],None,None):
            # treat missing bars for an OPEN position as a CRITICAL data-failure alert (deduped 1h).
            n,is_new=create_notification(db,user_id,"CRITICAL","DATA_FAILURE",pos.symbol,"Market data failure for open position",f"Could not fetch verified prices for {pos.symbol}. Treat position risk as unknown.",price=None,trigger=None,pnl=None,action="Check provider / DEMO status. Do not rely on stale prices.",link=f"/stocks/{pos.symbol}",dedup_hours=1)
            if is_new: created.append(n)
            continue
        if trailing and (not pos.trailing_stop or trailing>pos.trailing_stop):
            pos.trailing_stop=trailing
        # sessions_held update (approx)
        pos.sessions_held=sessions_since(pos.opened_at)
        price=bars[-1].close if bars else pos.avg_price
        pnl=(price-pos.avg_price)*pos.quantity
        for a in alerts:
            if a["category"] not in prefs.get("categories",["CRITICAL","HIGH","MEDIUM","LOW"]): continue
            n,is_new=create_notification(db,user_id,a["category"],a["type"],pos.symbol,a["title"],a["message"],price=price,trigger=a["trigger_level"],pnl=round(pnl,2),action=a["action"],link=f"/stocks/{pos.symbol}")
            if is_new: created.append(n)
        db.commit()
    # watchlist buy opportunities (medium, dedup daily via dedup_hours=20 same trigger)
    watches=db.query(Watchlist).filter(Watchlist.user_id==user_id).all()
    for w in watches[:20]:
        try:
            payload,_=analyze_symbol(w.symbol,db,cap,risk)
            if payload["evaluation"]["status"]=="BUY_CANDIDATE":
                n,is_new=create_notification(db,user_id,"MEDIUM","BUY_OPPORTUNITY",w.symbol,f"Buy opportunity — {w.symbol}",f"Score {payload['score']} {payload['evaluation']['strategy']} on latest bar. Review sizing before any approval.",price=payload["indicators"].get("price"),trigger=payload["evaluation"].get("entry_trigger"),pnl=None,action="Open stock detail and review Approval Centre. WAIT is not BUY.",link=f"/stocks/{w.symbol}",dedup_hours=20)
                if is_new: created.append(n)
        except HTTPException: continue
    return created

@app.post("/api/alerts/evaluate")
def evaluate_alerts(user=Depends(auth_csrf), db: Session=Depends(get_db)):
    created=evaluate_alerts_for_user(db,user.id)
    return {"created":len(created),"items":[c.to_dict() for c in created],"provider":provider_info()}

@app.get("/api/notifications")
def list_notifications(category: Optional[str]=None, unread_only: bool=False, limit:int=Query(50,le=200), offset:int=0, user=Depends(get_current), db: Session=Depends(get_db)):
    q=db.query(Notification).filter(Notification.user_id==user.id)
    if category: q=q.filter(Notification.category==category)
    if unread_only: q=q.filter(Notification.is_read==False)
    total=q.count(); rows=q.order_by(desc(Notification.created_at)).offset(offset).limit(limit).all()
    unread=db.query(Notification).filter(Notification.user_id==user.id,Notification.is_read==False).count()
    crit=db.query(Notification).filter(Notification.user_id==user.id,Notification.is_read==False,Notification.category=="CRITICAL").count()
    return {"total":total,"unread":unread,"critical_unread":crit,"items":[r.to_dict() for r in rows]}

@app.post("/api/notifications/{nid}/read")
def read_notif(nid:int, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    n=db.query(Notification).filter(Notification.id==nid,Notification.user_id==user.id).first()
    if not n: raise HTTPException(404,"Not found")
    n.is_read=True; db.commit(); return n.to_dict()

@app.post("/api/notifications/read-all")
def read_all(user=Depends(auth_csrf), db: Session=Depends(get_db)):
    db.query(Notification).filter(Notification.user_id==user.id,Notification.is_read==False).update({Notification.is_read:True}); db.commit(); return {"ok":True}

@app.get("/api/notifications/preferences")
def get_prefs(user=Depends(get_current), db: Session=Depends(get_db)):
    _,_,_,prefs=get_user_settings(db,user.id)
    return {**prefs,"email_configured":bool(settings.smtp_host and settings.smtp_to)}

@app.put("/api/notifications/preferences")
def put_prefs(body: PrefsIn, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    row,_,_,prefs=get_user_settings(db,user.id)
    prefs.update(body.model_dump(exclude_none=True)); row.alert_prefs=prefs; db.commit(); return prefs

# ---------- sizing calculator ----------
class SizeIn(BaseModel):
    capital: float; entry_price: float; stop_loss: float; risk_pct: float=0.5
@app.post("/api/calculator/position-size")
def calc_size(body: SizeIn, user=Depends(get_current)):
    # standalone where equity=cash=capital for calculator clarity
    return compute_sizing(equity=body.capital, available_cash=body.capital, entry_price=body.entry_price, stop_loss=body.stop_loss, risk_pct=body.risk_pct, max_position_pct=100, sector_limit_pct=100, max_portfolio_exposure_pct=100)

# ---------- backtest ----------
@app.post("/api/backtest")
def backtest(body: BacktestIn, user=Depends(auth_csrf), db: Session=Depends(get_db)):
    _,cap,risk,_=get_user_settings(db,user.id)
    sym=body.symbol.upper()
    bars=provider_bars(sym,400)
    try: bench=provider_bars("^NSEI",400)
    except HTTPException: bench=None
    result=run_backtest(sym,bars,bench,capital=body.capital,strategy_filter=body.strategy,config=risk,cost_pct=cap.get("transaction_cost_pct",0.1),slippage_pct=cap.get("slippage_pct",0.05))
    result["provider"]=provider_info(); result["data_source"]=provider_info()["source"]
    audit(db,user.id,"BACKTEST",f"{sym} trades={result['metrics']['trades']}"); db.commit()
    return result

# ---------- AI ----------
@app.post("/api/ai/explain")
def explain_stock(body: ExplainIn, user=Depends(get_current), db: Session=Depends(get_db)):
    _,cap,risk,_=get_user_settings(db,user.id)
    payload,bars=analyze_symbol(body.symbol,db,cap,risk)
    pack={"symbol":payload["symbol"],"score":payload["score"],"classification":payload["classification"],"indicators":payload["indicators"],"evaluation":payload["evaluation"],"sizing":payload.get("sizing_example"),"market_regime":payload.get("market_regime"),"provider":payload["provider"]}
    if body.alert_type:
        pos=db.query(Position).filter(Position.user_id==user.id,Position.symbol==body.symbol.upper(),Position.status=="OPEN").first()
        if pos:
            alerts,_,trailing=position_exit_alerts(pos,risk); pack["exit_alerts"]=alerts; pack["position"]={"quantity":pos.quantity,"avg_price":pos.avg_price,"stop_loss":pos.stop_loss,"target":pos.target,"sessions_held":sessions_since(pos.opened_at)}
    return {"explanation":ai_explain(pack),"structured":pack,"provider_info":provider_info(),"note":"AI explains structured quant output only; it cannot change signals, approve or execute trades."}

# ---------- dashboard ----------
@app.get("/api/dashboard")
def dashboard(user=Depends(get_current), db: Session=Depends(get_db)):
    _,cap,risk,_=get_user_settings(db,user.id)
    pf=portfolio(user,db)
    pending=db.query(Proposal).filter(Proposal.user_id==user.id,Proposal.status=="PENDING").count()
    crit=db.query(Notification).filter(Notification.user_id==user.id,Notification.category=="CRITICAL",Notification.is_read==False).count()
    opps=[r for r in LAST_SCAN["results"] if r["status"]=="BUY_CANDIDATE"][:5]
    if not opps and not LAST_SCAN["results"]:
        # light: don't auto-scan whole universe on dashboard; scopes says scheduled
        opps=[]
    return {"capital":cap,"portfolio_summary":pf["summary"],"top_opportunities":opps,"pending_approvals":pending,"critical_unread":crit,
            "provider":provider_info(),"last_provider_update":STATS["last_provider_update"],"kill_switch":kill_switch(db),
            "market_regime_note":"See Stock Explorer / Scanner for analysed market regime from benchmark SMA200."}
