from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, DateTime, Text, UniqueConstraint, JSON
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime, timezone
from .config import settings

_db_url = settings.database_url
if _db_url.startswith("postgresql://"):
    _db_url = "postgresql+psycopg://" + _db_url[len("postgresql://"):]
connect_args = {"check_same_thread": False} if _db_url.startswith("sqlite") else {}
engine = create_engine(_db_url, connect_args=connect_args, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()

def now(): return datetime.now(timezone.utc)

class User(Base):
    __tablename__="users"
    id=Column(Integer,primary_key=True); email=Column(String(320),unique=True,nullable=False,index=True)
    password_hash=Column(String(500),nullable=False); created_at=Column(DateTime(timezone=True),default=now)
    mfa_enabled=Column(Boolean,default=False); totp_secret_enc=Column(Text,nullable=True)
    totp_pending_enc=Column(Text,nullable=True); mfa_backup_hashes=Column(JSON,default=list)
    def to_dict(self): return {"id":self.id,"email":self.email,"mfa_enabled":bool(self.mfa_enabled)}

class SessionRow(Base):
    __tablename__="sessions"
    id=Column(String(64),primary_key=True); user_id=Column(Integer,nullable=False,index=True)
    token_hash=Column(String(128),nullable=False); csrf_token=Column(String(128),nullable=False)
    created_at=Column(DateTime(timezone=True),default=now); expires_at=Column(DateTime(timezone=True),nullable=False)

class UserSettings(Base):
    __tablename__="user_settings"
    user_id=Column(Integer,primary_key=True)
    capital=Column(JSON,default=dict); risk=Column(JSON,default=dict)
    alert_prefs=Column(JSON,default=dict); updated_at=Column(DateTime(timezone=True),default=now,onupdate=now)

class GlobalSetting(Base):
    __tablename__="global_settings"
    key=Column(String(64),primary_key=True); value=Column(JSON,default=dict)

class Position(Base):
    __tablename__="positions"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,nullable=False,index=True)
    symbol=Column(String(32),nullable=False,index=True); name=Column(String(200),default="")
    sector=Column(String(80),default="")
    quantity=Column(Integer,nullable=False); avg_price=Column(Float,nullable=False)
    entry_price=Column(Float,nullable=False); stop_loss=Column(Float,nullable=False)
    target=Column(Float,nullable=False); trailing_stop=Column(Float,nullable=True)
    strategy=Column(String(32),default="PULLBACK"); opened_at=Column(DateTime(timezone=True),default=now)
    sessions_held=Column(Integer,default=0); partial_done=Column(Boolean,default=False)
    status=Column(String(16),default="OPEN")
    __table_args__=(UniqueConstraint("user_id","symbol",name="uq_pos_user_symbol"),)

class Transaction(Base):
    __tablename__="transactions"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,nullable=False,index=True)
    symbol=Column(String(32),nullable=False,index=True); side=Column(String(8),nullable=False)
    quantity=Column(Integer,nullable=False); price=Column(Float,nullable=False); amount=Column(Float,nullable=False)
    cost=Column(Float,default=0.0); realized_pnl=Column(Float,default=0.0)
    proposal_id=Column(Integer,nullable=True); idempotency_key=Column(String(128),unique=True,nullable=True)
    created_at=Column(DateTime(timezone=True),default=now)
    def to_dict(self):
        return {"id":self.id,"user_id":self.user_id,"symbol":self.symbol,"side":self.side,"quantity":self.quantity,"price":self.price,"amount":self.amount,"cost":self.cost,"realized_pnl":self.realized_pnl,"proposal_id":self.proposal_id,"created_at":self.created_at.isoformat() if self.created_at else None}

class Proposal(Base):
    __tablename__="proposals"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,nullable=False,index=True)
    symbol=Column(String(32),nullable=False); side=Column(String(8),nullable=False); quantity=Column(Integer,nullable=False)
    entry_price=Column(Float,nullable=False); stop_loss=Column(Float,nullable=True); target=Column(Float,nullable=True)
    status=Column(String(24),default="PENDING",index=True); payload=Column(JSON,default=dict)
    idempotency_key=Column(String(128),unique=True,nullable=True)
    created_at=Column(DateTime(timezone=True),default=now); expires_at=Column(DateTime(timezone=True),nullable=False)
    decided_at=Column(DateTime(timezone=True),nullable=True)
    def to_dict(self):
        return {"id":self.id,"symbol":self.symbol,"side":self.side,"quantity":self.quantity,"entry_price":self.entry_price,"stop_loss":self.stop_loss,"target":self.target,"status":self.status,"payload":self.payload,"idempotency_key":self.idempotency_key,"created_at":self.created_at.isoformat() if self.created_at else None,"expires_at":self.expires_at.isoformat() if self.expires_at else None}

class Notification(Base):
    __tablename__="notifications"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,nullable=False,index=True)
    category=Column(String(16),nullable=False,index=True); ntype=Column(String(48),nullable=False)
    symbol=Column(String(32),default=""); title=Column(String(200),nullable=False); message=Column(Text,default="")
    price=Column(Float,nullable=True); trigger_level=Column(Float,nullable=True); pnl=Column(Float,nullable=True)
    action=Column(String(200),default=""); link=Column(String(200),default="")
    dedup_key=Column(String(256),nullable=False,index=True); is_read=Column(Boolean,default=False)
    delivery_status=Column(String(32),default="in_app"); data_freshness=Column(String(200),default="")
    created_at=Column(DateTime(timezone=True),default=now)
    def to_dict(self):
        return {"id":self.id,"category":self.category,"type":self.ntype,"symbol":self.symbol,"title":self.title,"message":self.message,"price":self.price,"trigger_level":self.trigger_level,"pnl":self.pnl,"action":self.action,"link":self.link,"read":self.is_read,"delivery_status":self.delivery_status,"data_freshness":self.data_freshness,"created_at":self.created_at.isoformat() if self.created_at else None}

class AuditLog(Base):
    __tablename__="audit_logs"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,nullable=True,index=True)
    action=Column(String(80),nullable=False); details=Column(Text,default="")
    created_at=Column(DateTime(timezone=True),default=now)

class Watchlist(Base):
    __tablename__="watchlist"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,nullable=False,index=True); symbol=Column(String(32),nullable=False)
    __table_args__=(UniqueConstraint("user_id","symbol",name="uq_watch"),)

def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()

def init_db():
    Base.metadata.create_all(bind=engine)
    _ensure_user_columns()

def _ensure_user_columns():
    """Additive shim for pre-Alembic local DBs: adds MFA columns if missing. No-op on fresh DBs."""
    from sqlalchemy import inspect, text
    try:
        insp = inspect(engine)
        if "users" not in insp.get_table_names(): return
        cols = {c["name"] for c in insp.get_columns("users")}
        wanted = {"mfa_enabled":"BOOLEAN DEFAULT 0","totp_secret_enc":"TEXT","totp_pending_enc":"TEXT","mfa_backup_hashes":"JSON"}
        with engine.begin() as conn:
            for name, ddl in wanted.items():
                if name not in cols:
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN {name} {ddl}"))
    except Exception:
        pass  # explicit migrations (alembic upgrade head) are the production path
