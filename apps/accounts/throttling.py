"""Brute-force protection for sign-in.

Two layers:
* per IP: DRF ``ScopedRateThrottle`` with the ``auth_login`` scope (settings);
* per account: failed attempts for one login are counted here, and after
  ``MAX_FAILED_LOGINS`` the login is locked for ``LOCKOUT_SECONDS``,
  even if the attacker rotates IPs.
"""

from __future__ import annotations

import hashlib
import time

from django.core.cache import cache

from apps.accounts.backends import canonical_login

MAX_FAILED_LOGINS = 5
LOCKOUT_SECONDS = 15 * 60


def _key(login: str) -> str:
    # "0501234567" and "+380 50 123 45 67" must share one counter.
    canonical = canonical_login(login)
    value = ':'.join(canonical) if canonical else login.strip().lower()
    digest = hashlib.sha256(value.encode()).hexdigest()
    return f'auth:failed-login:{digest}'


def login_locked_for(login: str) -> int:
    """Seconds left until this login may try again; 0 if it is not locked."""
    state = cache.get(_key(login))
    if not state or state['count'] < MAX_FAILED_LOGINS:
        return 0
    return max(int(state['reset_at'] - time.time()), 1)


def register_failed_login(login: str) -> None:
    key = _key(login)
    now = time.time()
    state = cache.get(key)
    if not state or state['reset_at'] <= now:
        state = {'count': 0, 'reset_at': now + LOCKOUT_SECONDS}
    state['count'] += 1
    cache.set(key, state, timeout=int(state['reset_at'] - now) + 1)


def reset_failed_logins(login: str) -> None:
    cache.delete(_key(login))
