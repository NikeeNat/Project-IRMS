
import uuid
from pathlib import Path

from flask import (
    Blueprint, current_app, g, jsonify, request, send_from_directory
)
from werkzeug.utils import secure_filename

from database.db import get_db
from models import (
    ALLOWED_TRANSITIONS,
    CATEGORIES,
    PRIORITIES,
    STATUSES,
    is_valid_iso_date,
    serialize_incident,
    utc_now_iso,
)
from routes.auth_helpers import (
    clean_str,
    get_json_dict,
    login_required,
    roles_required,
)

incidents_bp = Blueprint("incidents", __name__, url_prefix="/api/incidents")

INCIDENT_SELECT = """
    SELECT
        i.*,
        r.name AS reporter_name,
        a.name AS assigned_name
    FROM incidents i
    JOIN users r ON r.id = i.reporter_id
    LEFT JOIN users a ON a.id = i.assigned_to
"""

_PDF_SIG = b"%PDF-"
_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_JPEG_SIG = b"\xff\xd8\xff"
_GIF_SIGS = (b"GIF87a", b"GIF89a")


def _p():
    return "%s" if current_app.config.get("DATABASE_URL") else "?"


def _is_postgres():
    return bool(current_app.config.get("DATABASE_URL"))


def _placeholders(count):
    return ",".join(_p() for _ in range(count))


def _allowed_file(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config["ALLOWED_EXTENSIONS"]


def _matches_magic_bytes(stream, filename: str) -> bool:
    ext = filename.rsplit(".", 1)[1].lower() if "." in filename else ""
    pos = stream.tell()
    header = stream.read(16)
    stream.seek(pos)

    if ext == "png":
        return header.startswith(_PNG_SIG)
    if ext in ("jpg", "jpeg"):
        return header.startswith(_JPEG_SIG)
    if ext == "gif":
        return header.startswith(_GIF_SIGS)
    if ext == "webp":
        return (
            len(header) >= 12
            and header[:4] == b"RIFF"
            and header[8:12] == b"WEBP"
        )
    if ext == "pdf":
        return header.startswith(_PDF_SIG)

    return False


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _fetch_incident_with_timeline(conn, incident_id: int):
    p = _p()

    row = conn.execute(
        f"{INCIDENT_SELECT} WHERE i.id = {p}",
        (incident_id,),
    ).fetchone()

    if row is None:
        return None

    timeline = conn.execute(
        f"""
        SELECT * FROM incident_timeline
        WHERE incident_id = {p}
        ORDER BY id ASC
        """,
        (incident_id,),
    ).fetchall()

    return row, timeline


def _can_access_incident(user, incident_row) -> bool:
    if user["role"] in ("admin", "officer"):
        return True
    return incident_row["reporter_id"] == user["id"]


def _safe_upload_path(upload_dir: Path, stored_name: str):
    if not stored_name or "/" in stored_name or "\\" in stored_name:
        return None

    base = upload_dir.resolve()
    candidate = (base / stored_name).resolve()

    if not candidate.is_relative_to(base):
        return None

    return candidate


@incidents_bp.get("")
@login_required
def list_incidents():
    conn = get_db()
    user = g.current_user
    p = _p()

    clauses = []
    params = []

    if user["role"] == "reporter":
        clauses.append(f"i.reporter_id = {p}")
        params.append(user["id"])

    q = (request.args.get("q") or "").strip().lower()[:120]
    status = (request.args.get("status") or "").strip()
    category = (request.args.get("category") or "").strip()
    priority = (request.args.get("priority") or "").strip()

    try:
        limit = min(max(int(request.args.get("limit", 50)), 1), 200)
        offset = max(int(request.args.get("offset", 0)), 0)
    except ValueError:
        return jsonify({"error": "Invalid pagination parameters."}), 400

    if q:
        clauses.append(
            f"""
            (
                LOWER(i.title) LIKE {p} ESCAPE '\\'
                OR LOWER(i.location) LIKE {p} ESCAPE '\\'
                OR CAST(i.id AS TEXT) LIKE {p} ESCAPE '\\'
            )
            """
        )
        like_q = f"%{_escape_like(q)}%"
        params.extend([like_q, like_q, like_q])

    if status:
        clauses.append(f"i.status = {p}")
        params.append(status)

    if category:
        clauses.append(f"i.category = {p}")
        params.append(category)

    if priority:
        clauses.append(f"i.priority = {p}")
        params.append(priority)

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""

    total_row = conn.execute(
        f"""
        SELECT COUNT(*) AS total
        FROM incidents i{where_sql}
        """,
        params,
    ).fetchone()

    total = total_row["total"]

    rows = conn.execute(
        f"""
        {INCIDENT_SELECT}{where_sql}
        ORDER BY i.id DESC
        LIMIT {p} OFFSET {p}
        """,
        [*params, limit, offset],
    ).fetchall()

    if not rows:
        return jsonify({
            "incidents": [],
            "total": total,
            "limit": limit,
            "offset": offset,
        }), 200

    ids = [r["id"] for r in rows]
    tl_map = {}

    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        placeholders = _placeholders(len(chunk))

        tl_rows = conn.execute(
            f"""
            SELECT * FROM incident_timeline
            WHERE incident_id IN ({placeholders})
            ORDER BY id ASC
            """,
            chunk,
        ).fetchall()

        for timeline_row in tl_rows:
            tl_map.setdefault(
                timeline_row["incident_id"], []
            ).append(timeline_row)

    incidents = [
        serialize_incident(r, tl_map.get(r["id"], []))
        for r in rows
    ]

    return jsonify({
        "incidents": incidents,
        "total": total,
        "limit": limit,
        "offset": offset,
    }), 200


@incidents_bp.get("/<int:incident_id>")
@login_required
def get_incident(incident_id: int):
    conn = get_db()
    fetched = _fetch_incident_with_timeline(conn, incident_id)

    if fetched is None:
        return jsonify({"error": "Incident not found."}), 404

    row, timeline = fetched

    if not _can_access_incident(g.current_user, row):
        return jsonify({
            "error": "You do not have permission to view this incident."
        }), 403

    return jsonify({
        "incident": serialize_incident(row, timeline)
    }), 200


@incidents_bp.post("")
@login_required
def create_incident():
    is_multipart = bool(
        request.content_type
        and request.content_type.lower().startswith("multipart/form-data")
    )

    if is_multipart:
        data = request.form
        file_obj = request.files.get("evidenceFile")
    else:
        data, err_resp = get_json_dict()
        if err_resp:
            return err_resp
        file_obj = None

    limits = current_app.config["MAX_FIELD_LENGTHS"]

    title, err = clean_str(
        data, "title", limits["title"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    category, err = clean_str(data, "category", 80, required=True)
    if err:
        return jsonify({"error": err}), 400

    priority, err = clean_str(data, "priority", 40, required=True)
    if err:
        return jsonify({"error": err}), 400

    incident_date, err = clean_str(
        data, "incidentDate", 20, required=True
    )
    if err:
        return jsonify({"error": err}), 400

    location, err = clean_str(
        data, "location", limits["location"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    description, err = clean_str(
        data, "description", limits["description"], required=True
    )
    if err:
        return jsonify({"error": err}), 400

    people_involved, err = clean_str(
        data,
        "peopleInvolved",
        limits["peopleInvolved"],
        required=False,
    )
    if err:
        return jsonify({"error": err}), 400

    if category not in CATEGORIES:
        return jsonify({"error": "Invalid category selected."}), 400

    if priority not in PRIORITIES:
        return jsonify({"error": "Invalid priority selected."}), 400

    if not is_valid_iso_date(incident_date):
        return jsonify({
            "error": "Incident date must be a valid YYYY-MM-DD date."
        }), 400

    evidence_filename = ""
    evidence_stored_name = ""
    saved_path = None

    if file_obj and file_obj.filename:
        safe_orig = secure_filename(file_obj.filename)

        if not safe_orig or not _allowed_file(safe_orig):
            return jsonify({
                "error": (
                    "Unsupported file type. Upload PNG, JPG, GIF, WEBP, "
                    "or PDF files."
                )
            }), 400

        if not _matches_magic_bytes(file_obj.stream, safe_orig):
            return jsonify({
                "error": "File contents do not match the declared file extension."
            }), 400

        upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
        upload_dir.mkdir(parents=True, exist_ok=True)

        stored_name = f"{uuid.uuid4().hex}_{safe_orig}"
        saved_path = _safe_upload_path(upload_dir, stored_name)

        if saved_path is None:
            return jsonify({"error": "Invalid upload destination."}), 400

        file_obj.save(saved_path)
        evidence_filename = safe_orig
        evidence_stored_name = stored_name

    conn = get_db()
    now = utc_now_iso()
    user = g.current_user
    p = _p()

    try:
        values = (
            title,
            category,
            description,
            location,
            incident_date,
            people_involved,
            priority,
            user["id"],
            evidence_filename,
            evidence_stored_name,
            now,
            now,
        )

        if _is_postgres():
            incident_row = conn.execute(
                """
                INSERT INTO incidents (
                    title, category, description, location, incident_date,
                    people_involved, priority, status, reporter_id, assigned_to,
                    evidence_filename, evidence_stored_name, created_at, updated_at
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    'New', %s, NULL, %s, %s, %s, %s
                )
                RETURNING id
                """,
                values,
            ).fetchone()

            incident_id = incident_row["id"]
        else:
            cur = conn.execute(
                """
                INSERT INTO incidents (
                    title, category, description, location, incident_date,
                    people_involved, priority, status, reporter_id, assigned_to,
                    evidence_filename, evidence_stored_name, created_at, updated_at
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, 'New', ?, NULL, ?, ?, ?, ?
                )
                """,
                values,
            )

            incident_id = cur.lastrowid

        conn.execute(
            f"""
            INSERT INTO incident_timeline
                (incident_id, actor_id, text, created_at)
            VALUES ({p}, {p}, {p}, {p})
            """,
            (
                incident_id,
                user["id"],
                f"Report submitted by {user['name']}",
                now,
            ),
        )

        conn.commit()

    except Exception:
        conn.rollback()

        if saved_path is not None and saved_path.exists():
            saved_path.unlink(missing_ok=True)

        raise

    row, timeline = _fetch_incident_with_timeline(conn, incident_id)

    return jsonify({
        "incident": serialize_incident(row, timeline)
    }), 201


@incidents_bp.patch("/<int:incident_id>")
@roles_required("admin", "officer")
def update_incident(incident_id: int):
    conn = get_db()
    p = _p()

    fetched = _fetch_incident_with_timeline(conn, incident_id)

    if fetched is None:
        return jsonify({"error": "Incident not found."}), 404

    row, _ = fetched

    data, err_resp = get_json_dict()
    if err_resp:
        return err_resp

    new_status = row["status"]
    new_priority = row["priority"]
    new_assigned_to = row["assigned_to"]
    changes = []

    if "assignedTo" in data:
        raw_assignee = data["assignedTo"]

        if raw_assignee in (None, "", 0, "0"):
            candidate_assignee_id = None
            candidate_assignee_name = None
        else:
            if isinstance(raw_assignee, bool):
                return jsonify({"error": "Invalid assignee ID."}), 400

            try:
                candidate_assignee_id = int(raw_assignee)
            except (TypeError, ValueError):
                return jsonify({"error": "Invalid assignee ID."}), 400

            staff = conn.execute(
                f"""
                SELECT id, name, role, disabled_at
                FROM users WHERE id = {p}
                """,
                (candidate_assignee_id,),
            ).fetchone()

            if (
                staff is None
                or staff["disabled_at"] is not None
                or staff["role"] not in ("officer", "admin")
            ):
                return jsonify({
                    "error": "Assignee must be an active officer or admin."
                }), 400

            candidate_assignee_name = staff["name"]

        if candidate_assignee_id != row["assigned_to"]:
            before_name = row["assigned_name"] or "Unassigned"
            after_name = candidate_assignee_name or "Unassigned"

            changes.append(
                f"Assignee: {before_name} -> {after_name}"
            )
            new_assigned_to = candidate_assignee_id

    if "status" in data and data["status"] is not None:
        candidate_status, err = clean_str(
            data, "status", 40, required=True
        )

        if err or candidate_status not in STATUSES:
            return jsonify({"error": "Invalid status value."}), 400

        if candidate_status != row["status"]:
            allowed_next = ALLOWED_TRANSITIONS.get(
                row["status"], set()
            )

            if candidate_status not in allowed_next:
                return jsonify({
                    "error": (
                        f"Cannot transition incident from "
                        f"'{row['status']}' to '{candidate_status}'."
                    )
                }), 400

            if (
                candidate_status == "Assigned"
                and new_assigned_to is None
            ):
                return jsonify({
                    "error": (
                        "Select an officer or admin before setting "
                        "status to Assigned."
                    )
                }), 400

            changes.append(
                f"Status: {row['status']} -> {candidate_status}"
            )
            new_status = candidate_status

    if "priority" in data and data["priority"] is not None:
        candidate_priority, err = clean_str(
            data, "priority", 40, required=True
        )

        if err or candidate_priority not in PRIORITIES:
            return jsonify({"error": "Invalid priority value."}), 400

        if candidate_priority != row["priority"]:
            changes.append(
                f"Priority: {row['priority']} -> {candidate_priority}"
            )
            new_priority = candidate_priority

    limits = current_app.config["MAX_FIELD_LENGTHS"]

    note, err = clean_str(
        data, "note", limits["note"], required=False
    )

    if err:
        return jsonify({"error": err}), 400

    if not changes and not note:
        return jsonify({
            "error": "No changes or note provided."
        }), 400

    now = utc_now_iso()
    user = g.current_user

    try:
        conn.execute(
            f"""
            UPDATE incidents
            SET status = {p},
                priority = {p},
                assigned_to = {p},
                updated_at = {p}
            WHERE id = {p}
            """,
            (
                new_status,
                new_priority,
                new_assigned_to,
                now,
                incident_id,
            ),
        )

        if changes:
            conn.execute(
                f"""
                INSERT INTO incident_timeline
                    (incident_id, actor_id, text, created_at)
                VALUES ({p}, {p}, {p}, {p})
                """,
                (
                    incident_id,
                    user["id"],
                    f"{'; '.join(changes)} (by {user['name']})",
                    now,
                ),
            )

        if note:
            conn.execute(
                f"""
                INSERT INTO incident_timeline
                    (incident_id, actor_id, text, created_at)
                VALUES ({p}, {p}, {p}, {p})
                """,
                (
                    incident_id,
                    user["id"],
                    f"Note from {user['name']}: {note}",
                    now,
                ),
            )

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    updated_row, timeline = _fetch_incident_with_timeline(
        conn, incident_id
    )

    return jsonify({
        "incident": serialize_incident(updated_row, timeline)
    }), 200


@incidents_bp.delete("/<int:incident_id>")
@roles_required("admin")
def delete_incident(incident_id: int):
    conn = get_db()
    p = _p()

    row = conn.execute(
        f"SELECT * FROM incidents WHERE id = {p}",
        (incident_id,),
    ).fetchone()

    if row is None:
        return jsonify({"error": "Incident not found."}), 404

    stored_name = row["evidence_stored_name"]

    conn.execute(
        f"DELETE FROM incidents WHERE id = {p}",
        (incident_id,),
    )

    conn.commit()

    if stored_name:
        file_path = _safe_upload_path(
            Path(current_app.config["UPLOAD_FOLDER"]),
            stored_name,
        )

        if file_path is not None and file_path.exists():
            file_path.unlink(missing_ok=True)

    return jsonify({"ok": True}), 200


@incidents_bp.get("/<int:incident_id>/evidence")
@login_required
def get_evidence(incident_id: int):
    conn = get_db()
    p = _p()

    row = conn.execute(
        f"SELECT * FROM incidents WHERE id = {p}",
        (incident_id,),
    ).fetchone()

    if row is None:
        return jsonify({"error": "Incident not found."}), 404

    if not _can_access_incident(g.current_user, row):
        return jsonify({
            "error": "You do not have permission to access this evidence."
        }), 403

    stored_name = row["evidence_stored_name"]

    if not stored_name:
        return jsonify({
            "error": "No evidence file attached to this incident."
        }), 404

    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])

    file_path = _safe_upload_path(upload_dir, stored_name)

    if file_path is None or not file_path.is_file():
        return jsonify({
            "error": "Evidence file could not be found on disk."
        }), 404

    download_name = row["evidence_filename"] or stored_name
    is_pdf = download_name.lower().endswith(".pdf")

    resp = send_from_directory(
        str(upload_dir.resolve()),
        stored_name,
        download_name=download_name,
        as_attachment=is_pdf,
    )

    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"

    return resp
