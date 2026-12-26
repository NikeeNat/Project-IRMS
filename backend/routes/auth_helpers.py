import time
from collections import defaultdict, deque
from functools import wraps
from flask import current_app, g, jsonify, request, session

from database.db import get_db

# shortcut: in-memory single-process rate limiter; swap for Redis/reverse-proxy limits in multi-worker prod
_RATE_BUCKETS = defaultdict(deque)


def reset_rate_limits() -> None:
    _RATE_BUCKETS.clear()


def check_rate_limit(bucket: str, key: str, max_calls: int, window_sec: int) -> bool:
    """Return True if allowed, False if caller exceeded max_calls in window_sec."""
    if current_app.config.get("DISABLE_RATE_LIMIT"):
        return True
    now = time.monotonic()
    cutoff = now - window_sec
    if len(_RATE_BUCKETS) > 2000:
        stale_keys = [
            k for k, dq in _RATE_BUCKETS.items() if not dq or dq[-1] < cutoff
        ]
        for k in stale_keys:
            _RATE_BUCKETS.pop(k, None)
    q = _RATE_BUCKETS[(bucket, key)]
    while q and q[0] < cutoff:
        q.popleft()
    if len(q) >= max_calls:
        return False
    q.append(now)
    return True


def get_json_dict():
    """Return (dict, None) for valid JSON object bodies, else (None, error_response)."""
    raw = request.get_json(silent=True)
    if raw is None:
        return {}, None
    if not isinstance(raw, dict):
        return None, (jsonify({"error": "Request body must be a JSON object."}), 400)
    return raw, None


def clean_str(data, key: str, max_len: int, required: bool = False, strip: bool = True):
    """Safely extract and validate a string field. Returns (value, error_msg)."""
    val = data.get(key)
    if val is None:
        if required:
            return None, f"{key} is required."
        return "", None
    if not isinstance(val, str):
        return None, f"{key} must be a string."
    if strip:
        val = val.strip()
    if required and not val:
        return None, f"{key} is required."
    if len(val) > max_len:
        return None, f"{key} exceeds the maximum length of {max_len} characters."
    return val, None


def get_current_user():
    user_id = session.get("user_id")
    session_sv = session.get("sv")
    if not user_id or not isinstance(user_id, int):
        return None
    row = (
        get_db()
        .execute(
            "SELECT id, name, email, password_hash, role, dept, session_version, disabled_at, created_at "
            "FROM users WHERE id = ?",
            (user_id,),
        )
        .fetchone()
    )
    if row is None or row["disabled_at"] is not None:
        session.clear()
        return None
    if session_sv != row["session_version"]:
        session.clear()
        return None
    return row


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if user is None:
            return jsonify({"error": "Authentication required."}), 401
        g.current_user = user
        return fn(*args, **kwargs)

    return wrapper


def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if g.current_user["role"] not in roles:
                return (
                    jsonify({"error": "You do not have permission to perform this action."}),
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator
