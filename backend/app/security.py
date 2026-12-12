import hashlib, hmac, secrets
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError

ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16)

def hash_password(pw: str) -> str: return ph.hash(pw)
def verify_password(pw: str, h: str) -> bool:
    try: return ph.verify(h, pw)
    except (VerifyMismatchError, VerificationError, Exception): return False
def needs_rehash(h: str) -> bool:
    try: return ph.check_needs_rehash(h)
    except Exception: return False

def token_hash(tok: str) -> str: return hashlib.sha256(tok.encode()).hexdigest()
def new_token() -> str: return secrets.token_urlsafe(32)
def new_csrf() -> str: return secrets.token_urlsafe(32)
def secure_compare(a,b): return hmac.compare_digest(a or "", b or "")
