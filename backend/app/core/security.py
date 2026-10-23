"""Password hashing, session tokens, and CSRF tokens.

* Passwords: Argon2id (argon2-cffi) with OWASP's recommended minimum
  parameters (19 MiB memory, 2 iterations, 1 lane). Hashes are self-describing,
  so parameters can be raised later; ``needs_rehash`` upgrades on next sign-in.
* Session ids: 32 random bytes (``secrets.token_urlsafe``). Only the SHA-256
  hash is stored, so a database leak does not reveal usable cookies.
* CSRF tokens: an HMAC of the session id. JavaScript can read the CSRF token
  (it is returned by the API) but never the session id (HttpOnly cookie), and
  another site can read neither.

Nothing in this module logs its inputs or outputs.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
from datetime import UTC, datetime

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1, hash_len=32, salt_len=16)

# Each Argon2 computation needs ~19 MiB. Without a cap, a burst of sign-ins
# (up to the server's 40 worker threads) could need ~760 MiB and exhaust a
# small instance. Extra requests wait their turn instead.
MAX_CONCURRENT_HASHES = 4
_hash_slots = threading.BoundedSemaphore(MAX_CONCURRENT_HASHES)

# Used to spend the same time on "unknown account" as on "wrong password".
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

SESSION_TOKEN_RE = re.compile(r"^[A-Za-z0-9_\-]{40,64}$")
_CSRF_LABEL = b"mystery-engine:csrf:v1"


def now() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    with _hash_slots:
        return _hasher.hash(password)


def verify_password(stored_hash: str | None, password: str) -> bool:
    """True only for a correct password. Always does the full amount of work."""
    try:
        with _hash_slots:
            return _hasher.verify(stored_hash or _DUMMY_HASH, password) and stored_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return True


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token_for(session_token: str) -> str:
    return hmac.new(session_token.encode(), _CSRF_LABEL, hashlib.sha256).hexdigest()


def csrf_matches(session_token: str, presented: str | None) -> bool:
    if not presented or len(presented) > 128:
        return False
    return hmac.compare_digest(csrf_token_for(session_token), presented)


def bucket_key(scope: str, identifier: str) -> str:
    """Rate-limit bucket id. Hashed, so emails and addresses are not stored in clear."""
    return hashlib.sha256(f"{scope}:{identifier}".encode()).hexdigest()
