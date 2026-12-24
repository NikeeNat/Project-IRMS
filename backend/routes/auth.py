
from flask import Blueprint, current_app, g, jsonify, make_response, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_db
from models import is_valid_email, serialize_user, utc_now_iso
from routes.auth_helpers import (
    check_rate_limit,
    clean_str,
    get_json_dict,
    login_required,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

_DUMMY_HASH = generate_password_hash(
    "dummy-timing-equalizer",
    method="pbkdf2:sha256",
)


def _placeholder():
    return "%s" if current_app.config.get("DATABASE_URL") else "?"


@auth_bp.post("/login")
def login():
    data, err_resp = get_json_dict()
    if err_resp:
        return err_resp

    limits = current_app.config["MAX_FIELD_LENGTHS"]

    email_raw, err = clean_str(
        data, "email", limits["email"], required=True
    )
    if err:
        return jsonify({"error": "Email and password are required."}), 400

    password, err = clean_str(
        data,
        "password",
        limits["password"],
        required=True,
        strip=False,
    )
    if err:
        return jsonify({"error": "Invalid email or password."}), 400

    email = email_raw.lower()

    if not is_valid_email(email):
        return jsonify({"error": "Enter a valid email address."}), 400

    client_ip = request.remote_addr or "local"

    if not check_rate_limit(
        "login", f"{client_ip}:{email}", max_calls=10, window_sec=60
    ):
        return jsonify({
            "error": "Too many login attempts. Please wait a minute and try again."
        }), 429

    conn = get_db()
    p = _placeholder()

    user = conn.execute(
        f"SELECT * FROM users WHERE email = {p}",
        (email,),
    ).fetchone()

    if user is None:
        check_rate_limit(
            "login_ip", client_ip, max_calls=30, window_sec=60
        )
        check_password_hash(_DUMMY_HASH, password)
        return jsonify({"error": "Invalid email or password."}), 401

    if (
        user["disabled_at"] is not None
        or not check_password_hash(user["password_hash"], password)
    ):
        return jsonify({"error": "Invalid email or password."}), 401

    session.clear()
    session["user_id"] = user["id"]
    session["sv"] = user["session_version"]

    return jsonify({"user": serialize_user(user)}), 200


@auth_bp.post("/register")
def register():
    client_ip = request.remote_addr or "local"

    if not check_rate_limit(
        "register", client_ip, max_calls=10, window_sec=60
    ):
        return jsonify({
            "error": "Too many registration attempts. Please try again shortly."
        }), 429

    data, err_resp = get_json_dict()
    if err_resp:
        return err_resp

    limits = current_app.config["MAX_FIELD_LENGTHS"]

    name, err = clean_str(
        data, "name", limits["name"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    email_raw, err = clean_str(
        data, "email", limits["email"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    dept, err = clean_str(
        data, "dept", limits["dept"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    password, err = clean_str(
        data,
        "password",
        limits["password"],
        required=True,
        strip=False,
    )
    if err:
        return jsonify({"error": err}), 400

    email = email_raw.lower()

    if not is_valid_email(email):
        return jsonify({"error": "Enter a valid email address."}), 400

    if len(password) < 6:
        return jsonify({
            "error": "Password must be at least 6 characters."
        }), 400

    conn = get_db()
    p = _placeholder()

    existing = conn.execute(
        f"SELECT id FROM users WHERE email = {p}",
        (email,),
    ).fetchone()

    if existing is not None:
        return jsonify({
            "error": "Unable to complete registration with that email."
        }), 409

    now = utc_now_iso()
    pw_hash = generate_password_hash(
        password,
        method="pbkdf2:sha256",
    )

    if current_app.config.get("DATABASE_URL"):
        user = conn.execute(
            """
            INSERT INTO users
                (name, email, password_hash, role, dept,
                 session_version, created_at)
            VALUES (%s, %s, %s, 'reporter', %s, 1, %s)
            RETURNING *
            """,
            (name, email, pw_hash, dept, now),
        ).fetchone()
    else:
        cur = conn.execute(
            """
            INSERT INTO users
                (name, email, password_hash, role, dept,
                 session_version, created_at)
            VALUES (?, ?, ?, 'reporter', ?, 1, ?)
            """,
            (name, email, pw_hash, dept, now),
        )

        user = conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()

    conn.commit()

    session.clear()
    session["user_id"] = user["id"]
    session["sv"] = user["session_version"]

    return jsonify({"user": serialize_user(user)}), 201


@auth_bp.post("/logout")
def logout():
    session.clear()

    resp = make_response(jsonify({"ok": True}), 200)
    resp.headers["Clear-Site-Data"] = '"cookies", "storage", "cache"'

    return resp


@auth_bp.get("/me")
@login_required
def me():
    return jsonify({
        "user": serialize_user(g.current_user)
    }), 200


@auth_bp.put("/profile")
@login_required
def update_profile():
    data, err_resp = get_json_dict()
    if err_resp:
        return err_resp

    limits = current_app.config["MAX_FIELD_LENGTHS"]

    name, err = clean_str(
        data, "name", limits["name"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    dept, err = clean_str(
        data, "dept", limits["dept"], required=False
    )
    if err:
        return jsonify({"error": err}), 400

    current_password, err = clean_str(
        data,
        "currentPassword",
        limits["password"],
        required=False,
        strip=False,
    )
    if err:
        return jsonify({"error": err}), 400

    new_password, err = clean_str(
        data,
        "newPassword",
        limits["password"],
        required=False,
        strip=False,
    )
    if err:
        return jsonify({"error": err}), 400

    conn = get_db()
    user = g.current_user
    p = _placeholder()

    pw_hash = user["password_hash"]
    new_sv = user["session_version"]

    if new_password:
        if not current_password:
            return jsonify({
                "error": "Current password is required to set a new password."
            }), 400

        if not check_password_hash(
            user["password_hash"], current_password
        ):
            return jsonify({
                "error": "Current password is incorrect."
            }), 400

        if len(new_password) < 6:
            return jsonify({
                "error": "New password must be at least 6 characters."
            }), 400

        pw_hash = generate_password_hash(
            new_password,
            method="pbkdf2:sha256",
        )
        new_sv += 1

    conn.execute(
        f"""
        UPDATE users
        SET name = {p},
            dept = {p},
            password_hash = {p},
            session_version = {p}
        WHERE id = {p}
        """,
        (name, dept, pw_hash, new_sv, user["id"]),
    )

    conn.commit()

    if new_sv != user["session_version"]:
        session.clear()
        session["user_id"] = user["id"]
        session["sv"] = new_sv

    updated = conn.execute(
        f"SELECT * FROM users WHERE id = {p}",
        (user["id"],),
    ).fetchone()

    return jsonify({
        "user": serialize_user(updated)
    }), 200
