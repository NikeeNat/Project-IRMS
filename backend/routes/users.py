from flask import Blueprint, current_app, g, jsonify, request
from werkzeug.security import generate_password_hash

from database.db import get_db, is_unique_violation
from models import ROLES, is_valid_email, serialize_user, utc_now_iso
from routes.auth_helpers import clean_str, get_json_dict, roles_required

users_bp = Blueprint("users", __name__, url_prefix="/api/users")


@users_bp.get("")
@roles_required("admin")
def list_users():
    try:
        limit = min(max(int(request.args.get("limit", 200)), 1), 500)
        offset = max(int(request.args.get("offset", 0)), 0)
    except ValueError:
        return jsonify({"error": "Invalid pagination parameters."}), 400
    rows = (
        get_db()
        .execute("SELECT * FROM users ORDER BY id ASC LIMIT ? OFFSET ?", (limit, offset))
        .fetchall()
    )
    return jsonify({"users": [serialize_user(r) for r in rows]}), 200


@users_bp.get("/officers")
@roles_required("admin", "officer")
def list_officers():
    rows = (
        get_db()
        .execute(
            "SELECT * FROM users WHERE role IN ('officer', 'admin') AND disabled_at IS NULL ORDER BY name ASC"
        )
        .fetchall()
    )
    return jsonify({"users": [serialize_user(r) for r in rows]}), 200


@users_bp.post("")
@roles_required("admin")
def create_user():
    data, err_resp = get_json_dict()
    if err_resp:
        return err_resp

    limits = current_app.config["MAX_FIELD_LENGTHS"]
    name, err = clean_str(data, "name", limits["name"], required=True)
    if err:
        return jsonify({"error": err}), 400
    email_raw, err = clean_str(data, "email", limits["email"], required=True)
    if err:
        return jsonify({"error": err}), 400
    dept, err = clean_str(data, "dept", limits["dept"], required=False)
    if err:
        return jsonify({"error": err}), 400
    role, err = clean_str(data, "role", 30, required=True)
    if err:
        return jsonify({"error": err}), 400
    password, err = clean_str(data, "password", limits["password"], required=True, strip=False)
    if err:
        return jsonify({"error": err}), 400

    email = email_raw.lower()
    if not is_valid_email(email):
        return jsonify({"error": "Enter a valid email address."}), 400
    if role not in ROLES:
        return jsonify({"error": "Invalid role selected."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400

    conn = get_db()
    existing = conn.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email,)).fetchone()
    if existing is not None:
        return jsonify({"error": "A user with that email already exists."}), 409

    now = utc_now_iso()
    pw_hash = generate_password_hash(password, method="pbkdf2:sha256")
    try:
        new_id = conn.insert_returning_id(
            """
            INSERT INTO users (name, email, password_hash, role, dept, session_version, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (name, email, pw_hash, role, dept, now),
        )
        conn.commit()
    except Exception as exc:
        if is_unique_violation(exc):
            conn.rollback()
            return jsonify({"error": "A user with that email already exists."}), 409
        raise

    created = conn.execute("SELECT * FROM users WHERE id = ?", (new_id,)).fetchone()
    return jsonify({"user": serialize_user(created)}), 201


@users_bp.delete("/<int:user_id>")
@roles_required("admin")
def delete_user(user_id: int):
    if user_id == g.current_user["id"]:
        return jsonify({"error": "You cannot delete your own account."}), 400

    conn = get_db()
    existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if existing is None:
        return jsonify({"error": "User not found."}), 404

    inc_count = conn.execute(
        "SELECT COUNT(*) FROM incidents WHERE reporter_id = ?", (user_id,)
    ).fetchone()[0]

    if inc_count > 0:
        # Soft-disable to preserve incident records, timelines, and uploaded evidence
        now = utc_now_iso()
        conn.execute(
            "UPDATE users SET disabled_at = ?, session_version = session_version + 1 WHERE id = ?",
            (now, user_id),
        )
        conn.execute("UPDATE incidents SET assigned_to = NULL WHERE assigned_to = ?", (user_id,))
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return jsonify({"ok": True, "action": "disabled", "user": serialize_user(updated)}), 200

    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    return jsonify({"ok": True, "action": "deleted"}), 200
