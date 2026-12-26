"""Slows down people who keep guessing. Kept in memory, so a restart forgets it."""
import threading
import time

from .errors import TooMany

_fails = {}
_fail_lock = threading.Lock()
MAX_FAILS, WINDOW = 8, 15 * 60


def check(key):
    now = time.time()
    kind = key.split("|")[0]
    limit = {"acct": MAX_FAILS, "reset": 3}.get(kind, MAX_FAILS * 4)  # many people may share an office IP
    with _fail_lock:
        hits = [t for t in _fails.get(key, []) if now - t < WINDOW]
        _fails[key] = hits
        if len(hits) >= limit:
            raise TooMany("Too many attempts. Try again in 15 minutes.")


def fail(key):
    with _fail_lock:
        _fails.setdefault(key, []).append(time.time())


def clear(key):
    with _fail_lock:
        _fails.pop(key, None)
