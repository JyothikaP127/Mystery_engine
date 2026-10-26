"""Abuse limits for the Mystery Lab.

Two kinds of protection:

* **Solver slots (always on).** Validation, generation, and publishing run the
  solver for up to several seconds each. At most ``MAX_CONCURRENT_SOLVER_RUNS``
  run at once per process; a request that finds every slot taken gets 503
  immediately instead of queueing threads, so bursts cannot exhaust the CPU.
* **Quotas (production only, ``Settings.lab_public``).** Counted per account
  (the production Lab needs a signed-in session), and also for all accounts
  together (``total``): many accounts cannot add up to more than the small
  server can afford. Counters reuse the ``auth_rate_limits`` table: each
  increment is one atomic statement, committed before the work starts, so
  parallel requests cannot slip past a limit.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import bucket_key
from app.models.lab import LabDraft
from app.services.auth import _hit, _release, _retry_after

MAX_CONCURRENT_SOLVER_RUNS = 2
_solver_slots = threading.BoundedSemaphore(MAX_CONCURRENT_SOLVER_RUNS)

# Drafts one account may keep (claimed drafts count too).
MAX_DRAFTS_PER_ACCOUNT = 100


@dataclass(frozen=True)
class Quota:
    per_account: int
    window: timedelta
    total: int | None = None  # all accounts together; None = no site-wide cap


HOUR = timedelta(hours=1)
QUOTAS: dict[str, Quota] = {
    # New drafts: blank, copied from a puzzle, or generated.
    "create": Quota(per_account=60, window=HOUR, total=600),
    # Validation and publishing (each runs the solver, up to 5 s).
    "solve": Quota(per_account=120, window=HOUR, total=600),
    # Generation is the heaviest operation (up to 25 s of solver work).
    "generate": Quota(per_account=10, window=HOUR, total=60),
    # Successful publications (what appears in the Arena).
    "publish": Quota(per_account=10, window=timedelta(days=1), total=100),
}


@contextmanager
def solver_slot() -> Iterator[None]:
    if not _solver_slots.acquire(blocking=False):
        raise AppError(503, "lab_busy", "The puzzle checker is busy right now. Try again in a few seconds.",
                       headers={"Retry-After": "5"})
    try:
        yield
    finally:
        _solver_slots.release()


def _limit_reached(retry_after: int, site_wide: bool = False) -> AppError:
    minutes = max(1, round(retry_after / 60))
    who = "The Mystery Lab has reached its limit for everyone" if site_wide else "You have reached the Mystery Lab limit"
    return AppError(429, "lab_limit_reached",
                    f"{who} for now. Try again in about {minutes} minute{'s' if minutes != 1 else ''}.",
                    {"retry_after_seconds": retry_after}, headers={"Retry-After": str(retry_after)})


def reserve(db: Session, action: str, user_id: str) -> list[str]:
    """Count one ``action`` for the account and for everyone, or refuse with 429.

    Returns the buckets that were counted, so a caller can give the attempt
    back with ``release`` when the work did not happen.
    """
    quota = QUOTAS[action]
    buckets = [(bucket_key(f"lab-{action}-user", user_id), quota.per_account, False)]
    if quota.total is not None:
        buckets.append((bucket_key(f"lab-{action}-all", "all"), quota.total, True))
    counted = []
    for bucket, limit, site_wide in buckets:
        count, started = _hit(db, bucket, quota.window)
        counted.append(bucket)
        if count > limit:
            db.commit()
            raise _limit_reached(_retry_after(started, quota.window), site_wide)
    db.commit()
    return counted


def release(db: Session, buckets: list[str]) -> None:
    for bucket in buckets:
        _release(db, bucket)
    db.commit()


def check_draft_capacity(db: Session, user_id: str | None) -> None:
    if user_id is None:
        return
    held = db.scalar(select(func.count()).select_from(LabDraft).where(LabDraft.owner_id == user_id)) or 0
    if held >= MAX_DRAFTS_PER_ACCOUNT:
        raise AppError(422, "draft_limit_reached",
                       f"Your account already keeps {MAX_DRAFTS_PER_ACCOUNT} drafts, the most allowed. "
                       "Delete drafts you no longer need, then try again.")
