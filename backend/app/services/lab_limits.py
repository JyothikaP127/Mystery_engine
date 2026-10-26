"""Abuse limits for the Mystery Lab.

Two kinds of protection:

* **Solver slots (always on).** Validation, generation, and publishing run the
  solver for up to several seconds each. At most ``MAX_CONCURRENT_SOLVER_RUNS``
  run at once per process; a request that finds every slot taken gets 503
  immediately instead of queueing threads, so bursts cannot exhaust the CPU.
* **Quotas (production only, ``Settings.lab_public``).** Counted per account
  when signed in, otherwise per client address plus one shared bucket for
  all anonymous visitors (client addresses can be spoofed behind a proxy;
  see docs/deployment.md). Counters reuse the ``auth_rate_limits`` table:
  each increment is one atomic statement, committed before the work starts,
  so parallel requests cannot slip past a limit.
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
    per_client: int        # one anonymous client address
    anonymous_total: int   # all anonymous visitors together
    window: timedelta


HOUR = timedelta(hours=1)
QUOTAS: dict[str, Quota] = {
    # New drafts: blank, copied from a puzzle, or generated.
    "create": Quota(per_account=60, per_client=20, anonymous_total=300, window=HOUR),
    # Validation and publishing (each runs the solver).
    "solve": Quota(per_account=120, per_client=40, anonymous_total=600, window=HOUR),
    # Generation is the heaviest operation (up to 25 s of solver work).
    "generate": Quota(per_account=10, per_client=5, anonymous_total=50, window=HOUR),
    # Successful publications. Anonymous visitors cannot publish in production.
    "publish": Quota(per_account=10, per_client=0, anonymous_total=0, window=timedelta(days=1)),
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


def _limit_reached(retry_after: int) -> AppError:
    minutes = max(1, round(retry_after / 60))
    return AppError(429, "lab_limit_reached",
                    f"You have reached the Mystery Lab limit for now. Try again in about {minutes} "
                    f"minute{'s' if minutes != 1 else ''}.",
                    {"retry_after_seconds": retry_after}, headers={"Retry-After": str(retry_after)})


def _buckets(action: str, user_id: str | None, client: str) -> list[tuple[str, int]]:
    quota = QUOTAS[action]
    if user_id is not None:
        return [(bucket_key(f"lab-{action}-user", user_id), quota.per_account)]
    return [(bucket_key(f"lab-{action}-client", client), quota.per_client),
            (bucket_key(f"lab-{action}-anonymous", "all"), quota.anonymous_total)]


def reserve(db: Session, action: str, user_id: str | None, client: str) -> list[str]:
    """Count one ``action`` against every bucket that applies, or refuse with 429.

    Returns the buckets that were counted, so a caller can give the attempt
    back with ``release`` when the work did not happen.
    """
    window = QUOTAS[action].window
    counted, refused = [], None
    for bucket, limit in _buckets(action, user_id, client):
        count, started = _hit(db, bucket, window)
        counted.append(bucket)
        if count > limit:
            refused = _retry_after(started, window)
            break
    db.commit()
    if refused is not None:
        raise _limit_reached(refused)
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
