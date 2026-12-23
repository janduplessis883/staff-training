"""Password and TOTP verification for the single shared administrator account."""
import base64
import binascii
import hmac
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import pyotp

AUTH_DB = Path(__file__).resolve().parent / ".streamlit" / "auth-state.sqlite3"
MAX_FAILURES = 5
LOCK_SECONDS = 60
SESSION_SECONDS = 8 * 60 * 60


def valid_secret(secret: object) -> bool:
    if not isinstance(secret, str) or not re.fullmatch(r"[A-Z2-7]{32,}", secret):
        return False
    try:
        return len(base64.b32decode(secret + "=" * (-len(secret) % 8))) >= 20
    except binascii.Error:
        return False


def authenticate(password: str, code: str, expected: str, secret: str,
                 db_path: Path = AUTH_DB, *, now: float | None = None) -> str:
    """Return 'ok', 'invalid', or 'locked'; serialize attempts across sessions."""
    if not expected or not valid_secret(secret):
        raise ValueError("Authentication is not configured.")

    with closing(sqlite3.connect(db_path, timeout=5)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS auth_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            failures INTEGER NOT NULL, locked_until REAL NOT NULL,
            last_counter INTEGER NOT NULL
        )""")
        db.execute("INSERT OR IGNORE INTO auth_state VALUES (1, 0, 0, -1)")
        failures, locked_until, last_counter = db.execute(
            "SELECT failures, locked_until, last_counter FROM auth_state WHERE id = 1"
        ).fetchone()
        current = time.time() if now is None else now
        if current < locked_until:
            return "locked"
        if locked_until:
            failures = 0

        counter = int(current // 30)
        matched = None
        if hmac.compare_digest(password.encode(), expected.encode()) and re.fullmatch(r"[0-9]{6}", code):
            totp = pyotp.TOTP(secret)
            # Allow a single 30-second step of clock drift in either direction.
            for step in (counter, counter - 1, counter + 1):
                if step > last_counter and hmac.compare_digest(code, totp.generate_otp(step)):
                    matched = step
                    break
        if matched is not None:
            db.execute("UPDATE auth_state SET failures = 0, locked_until = 0, last_counter = ? WHERE id = 1",
                       (matched,))
            return "ok"

        failures += 1
        locked_until = current + LOCK_SECONDS if failures >= MAX_FAILURES else 0
        db.execute("UPDATE auth_state SET failures = ?, locked_until = ? WHERE id = 1",
                   (failures, locked_until))
        return "locked" if locked_until else "invalid"
