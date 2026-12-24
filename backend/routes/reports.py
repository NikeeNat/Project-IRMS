
from flask import Blueprint, current_app, g, jsonify, request

from database.db import get_db
from models import PRIORITIES, STATUSES, is_valid_email, serialize_contact, utc_now_iso
from routes.auth_helpers import (
    check_rate_limit,
    clean_str,
    get_json_dict,
    login_required,
    roles_required,
)

reports_bp = Blueprint("reports", __name__, url_prefix="/api")


def _p():
    """Return the correct SQL placeholder for the active database."""
    return "%s" if current_app.config.get("DATABASE_URL") else "?"


def _is_postgres():
    return bool(current_app.config.get("DATABASE_URL"))


def _build_summary(conn, reporter_id=None, include_sensitive: bool = True) -> dict:
    if reporter_id is not None:
        rows = conn.execute(
            f"""
            SELECT status, priority, category
            FROM incidents
            WHERE reporter_id = {_p()}
            """,
            (reporter_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT status, priority, category FROM incidents"
        ).fetchall()

    by_status = {s: 0 for s in STATUSES}
    by_priority = {p: 0 for p in PRIORITIES}
    by_category = {}

    open_count = 0
    resolved_count = 0
    critical_count = 0

    for row in rows:
        st = row["status"]
        pr = row["priority"]
        cat = row["category"]

        by_status[st] = by_status.get(st, 0) + 1
        by_priority[pr] = by_priority.get(pr, 0) + 1
        by_category[cat] = by_category.get(cat, 0) + 1

        if st in ("Resolved", "Closed"):
            resolved_count += 1
        else:
            open_count += 1

        if pr == "Critical":
            critical_count += 1

    payload = {
        "total": len(rows),
        "open": open_count,
        "resolved": resolved_count,
        "byStatus": by_status,
        "byCategory": by_category,
    }

    if include_sensitive:
        payload["critical"] = critical_count
        payload["byPriority"] = by_priority

    return payload


@reports_bp.get("/reports/summary")
@login_required
def private_summary():
    user = g.current_user
    scope_reporter = user["id"] if user["role"] == "reporter" else None

    summary = _build_summary(
        get_db(),
        reporter_id=scope_reporter,
        include_sensitive=True,
    )

    return jsonify(summary), 200


@reports_bp.get("/reports/public-summary")
def public_summary():
    # Do not expose live Critical or priority counts publicly.
    summary = _build_summary(
        get_db(),
        reporter_id=None,
        include_sensitive=False,
    )

    return jsonify(summary), 200


@reports_bp.post("/contact")
def submit_contact():
    client_ip = request.remote_addr or "local"

    if not check_rate_limit(
        "contact",
        client_ip,
        max_calls=5,
        window_sec=60,
    ):
        return jsonify(
            {"error": "Too many messages submitted. Please wait a minute."}
        ), 429

    data, err_resp = get_json_dict()

    if err_resp:
        return err_resp

    limits = current_app.config["MAX_FIELD_LENGTHS"]

    full_name, err = clean_str(
        data, "fullName", limits["name"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    email, err = clean_str(
        data, "email", limits["email"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    phone, err = clean_str(
        data, "phone", limits["phone"], required=False
    )
    if err:
        return jsonify({"error": err}), 400

    address, err = clean_str(
        data, "address", limits["address"], required=False
    )
    if err:
        return jsonify({"error": err}), 400

    subject, err = clean_str(
        data, "subject", limits["subject"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    message, err = clean_str(
        data, "message", limits["message"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    if not is_valid_email(email):
        return jsonify({"error": "Enter a valid email address."}), 400

    conn = get_db()
    now = utc_now_iso()

    if _is_postgres():
        row = conn.execute(
            """
            INSERT INTO contact_messages (
                full_name, email, phone, address,
                subject, message, created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (full_name, email, phone, address, subject, message, now),
        ).fetchone()

        conn.commit()

    else:
        cur = conn.execute(
            """
            INSERT INTO contact_messages (
                full_name, email, phone, address,
                subject, message, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (full_name, email, phone, address, subject, message, now),
        )

        conn.commit()

        row = conn.execute(
            "SELECT * FROM contact_messages WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()

    return jsonify({"message": serialize_contact(row)}), 201


@reports_bp.get("/contact")
@roles_required("admin")
def list_contact_messages():
    try:
        limit = min(max(int(request.args.get("limit", 50)), 1), 200)
        offset = max(int(request.args.get("offset", 0)), 0)
    except ValueError:
        return jsonify({"error": "Invalid pagination parameters."}), 400

    conn = get_db()

    total_row = conn.execute(
        "SELECT COUNT(*) AS total FROM contact_messages"
    ).fetchone()

    total = total_row["total"]

    rows = conn.execute(
        f"""
        SELECT *
        FROM contact_messages
        ORDER BY id DESC
        LIMIT {_p()} OFFSET {_p()}
        """,
        (limit, offset),
    ).fetchall()

    return jsonify(
        {
            "messages": [serialize_contact(row) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    ), 200
