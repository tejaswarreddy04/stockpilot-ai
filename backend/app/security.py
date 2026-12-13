import base64, hashlib, hmac, os, secrets, struct, time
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

# ---------- MFA: TOTP (RFC 6238, stdlib) + at-rest encryption of the TOTP secret ----------
def _enc_key() -> bytes:
    from .config import settings
    return hashlib.sha256(("stockpilot-totp-v1:" + settings.secret_key).encode()).digest()

def _keystream(key: bytes, nonce: bytes, n: int) -> bytes:
    out = b""; counter = 0
    while len(out) < n:
        out += hmac.new(key, nonce + struct.pack(">I", counter), hashlib.sha256).digest(); counter += 1
    return out[:n]

def encrypt_secret(plaintext: str) -> str:
    """Encrypt-then-MAC (HMAC-SHA256 stream cipher) keyed from SECRET_KEY. Format v1:<b64 nonce>:<b64 ct>:<b64 mac>."""
    key = _enc_key(); nonce = os.urandom(16); data = plaintext.encode()
    ct = bytes(a ^ b for a, b in zip(data, _keystream(key, nonce, len(data))))
    mac = hmac.new(key, nonce + ct, hashlib.sha256).digest()
    return "v1:" + base64.b64encode(nonce).decode() + ":" + base64.b64encode(ct).decode() + ":" + base64.b64encode(mac).decode()

def decrypt_secret(stored: str) -> str:
    parts = (stored or "").split(":")
    if len(parts) != 4 or parts[0] != "v1": raise ValueError("bad encrypted secret format")
    nonce = base64.b64decode(parts[1]); ct = base64.b64decode(parts[2]); mac = base64.b64decode(parts[3])
    key = _enc_key(); expect = hmac.new(key, nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(mac, expect): raise ValueError("secret integrity check failed (SECRET_KEY changed?)")
    return bytes(a ^ b for a, b in zip(ct, _keystream(key, nonce, len(ct)))).decode()

def generate_totp_secret() -> str:
    return base64.b32encode(os.urandom(20)).decode().rstrip("=")

def _b32decode(secret_b32: str) -> bytes:
    s = secret_b32.replace(" ", "").upper(); s += "=" * (-len(s) % 8)
    return base64.b32decode(s)

def totp_code(secret_b32: str, at_time: float | None = None, digits: int = 6) -> str:
    counter = int((time.time() if at_time is None else at_time) // 30)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(_b32decode(secret_b32), msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = (struct.unpack(">I", digest[offset:offset+4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(value).zfill(digits)

def verify_totp(secret_b32: str, code: str, window: int = 1) -> bool:
    code = (code or "").replace(" ", "").replace("-", "")
    if len(code) != 6 or not code.isdigit(): return False
    now = time.time()
    for delta in range(-window, window + 1):
        if hmac.compare_digest(totp_code(secret_b32, now + delta * 30), code): return True
    return False

def otpauth_url(secret_b32: str, email: str, issuer: str = "StockPilot AI") -> str:
    from urllib.parse import quote
    return f"otpauth://totp/{quote(issuer)}:{quote(email)}?secret={secret_b32}&issuer={quote(issuer)}&digits=6&period=30"

def backup_code_hash(code: str) -> str:
    return hashlib.sha256(code.replace("-", "").upper().encode()).hexdigest()

def generate_backup_codes(n: int = 8) -> list[str]:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    codes = []
    for _ in range(n):
        raw = "".join(secrets.choice(alphabet) for _ in range(8))
        codes.append(raw[:4] + "-" + raw[4:])
    return codes

def verify_backup_code(code: str, hashes: list[str]) -> bool:
    h = backup_code_hash(code or "")
    return any(hmac.compare_digest(h, x) for x in (hashes or []))

# ---------- MFA login challenge (HMAC-signed, 5-minute expiry, no extra storage) ----------
def make_mfa_challenge(user_id: int, ttl: int = 300) -> str:
    from .config import settings
    payload = f"{user_id}.{int(time.time()) + ttl}"
    sig = hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"

def parse_mfa_challenge(challenge: str) -> int | None:
    from .config import settings
    try:
        uid, exp, sig = (challenge or "").split(".")
        payload = f"{uid}.{exp}"
        expect = hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expect): return None
        if int(exp) < time.time(): return None
        return int(uid)
    except Exception:
        return None

# ---------- Password reset (15-minute, HMAC-signed; password reset never reveals the old password) ----------
def make_password_reset_token(user_id: int, ttl: int = 900) -> str:
    from .config import settings
    payload = f"reset.{user_id}.{int(time.time()) + ttl}"
    sig = hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"

def parse_password_reset_token(token: str) -> int | None:
    from .config import settings
    try:
        purpose, uid, exp, sig = (token or "").split(".")
        if purpose != "reset": return None
        payload = f"{purpose}.{uid}.{exp}"
        expect = hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expect): return None
        if int(exp) < time.time(): return None
        return int(uid)
    except Exception:
        return None
