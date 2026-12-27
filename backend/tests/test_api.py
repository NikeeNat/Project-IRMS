import io
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from database.db import (  # noqa: E402
    _PgRow,
    _split_sql_statements,
    _translate_sql_to_pg,
    get_db,
    is_unique_violation,
)
from routes.auth_helpers import reset_rate_limits  # noqa: E402
from routes.incidents import INCIDENT_SELECT  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    reset_rate_limits()
    db_path = tmp_path / "test_irms.db"
    upload_dir = tmp_path / "uploads"
    test_app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": "",
            "DATABASE_PATH": str(db_path),
            "UPLOAD_FOLDER": str(upload_dir),
            "SECRET_KEY": "test-secret-key",
            "DISABLE_RATE_LIMIT": True,
        }
    )
    yield test_app


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_static_frontend_security_headers_and_api_404(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"IRMS" in res.data
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "script-src 'self'" in res.headers.get("Content-Security-Policy", "")
    assert "style-src 'self'" in res.headers.get("Content-Security-Policy", "")
    assert res.headers.get("Cross-Origin-Opener-Policy") == "same-origin"

    # Fixed SAST-17: /api and /apixyz must return 404, not 200
    assert client.get("/api").status_code == 404
    assert client.get("/apixyz").status_code == 404
    assert client.get("/../backend/config.py").status_code == 404
    nf = client.get("/does-not-exist")
    assert nf.status_code == 404
    assert b"Error 404" in nf.data

    # Optimized assets served cleanly
    assert client.get("/CSS/auth.css").status_code == 200
    assert client.get("/assets/icons.svg").status_code == 200
    assert client.get("/assets/favicon-32.png").status_code == 200
    assert client.get("/JS/constants.js").status_code == 200

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.get_json() == {"status": "ok", "db": "sqlite", "seeded": True}


def test_protected_pages_redirect_before_render(client):
    r_unauth = client.get("/report-incident.html", follow_redirects=False)
    assert r_unauth.status_code == 302
    assert r_unauth.headers["Location"] == "/login.html?redirect=report-incident.html"
    assert r_unauth.headers.get("Cache-Control") == "no-store"

    r_query = client.get("/incident-details.html?id=1001", follow_redirects=False)
    assert r_query.status_code == 302
    assert r_query.headers["Location"] == "/login.html?redirect=incident-details.html%3Fid%3D1001"
    assert r_query.headers.get("Cache-Control") == "no-store"

    assert login(client, "user@irms.test", "user123").status_code == 200
    r_admin = client.get("/admin.html", follow_redirects=False)
    assert r_admin.status_code == 302
    assert r_admin.headers["Location"] == "/dashboard.html?notice=forbidden"
    assert r_admin.headers.get("Cache-Control") == "no-store"

    r_ok = client.get("/report-incident.html", follow_redirects=False)
    assert r_ok.status_code == 200
    assert r_ok.headers.get("Cache-Control") == "no-store"
    assert b"Submit an incident report" in r_ok.data

    # Signed-in user cannot leave workspace for public/auth pages until logging out
    for pub_path in ("/", "/index.html", "/about.html", "/login.html", "/register.html"):
        r_pub = client.get(pub_path, follow_redirects=False)
        assert r_pub.status_code == 302, f"{pub_path} should redirect while signed in"
        assert r_pub.headers["Location"] == "/dashboard.html"
        assert r_pub.headers.get("Cache-Control") == "no-store"

    # After logout, public pages load again and workspace redirects back to login
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/", follow_redirects=False).status_code == 200
    assert client.get("/dashboard.html", follow_redirects=False).status_code == 302


def test_csrf_fetch_metadata_and_origin_guard(client):
    r1 = client.post(
        "/api/auth/login",
        json={"email": "admin@irms.test", "password": "admin123"},
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert r1.status_code == 403

    r2 = client.post(
        "/api/auth/login",
        json={"email": "admin@irms.test", "password": "admin123"},
        headers={"Origin": "https://evil.example"},
    )
    assert r2.status_code == 403


def test_malformed_json_and_field_bounds_return_400(client):
    # List instead of object must return 400, not 500
    assert client.post("/api/auth/login", json=["bad"]).status_code == 400
    assert (
        client.post(
            "/api/contact",
            json={"fullName": 123, "email": "a@b.com", "subject": "Hi", "message": "Test"},
        ).status_code
        == 400
    )
    # Oversized password rejected cleanly
    assert (
        client.post(
            "/api/auth/register",
            json={"name": "Big", "email": "big@irms.test", "dept": "IT", "password": "a" * 200},
        ).status_code
        == 400
    )


def test_auth_lifecycle_and_session_revocation(app):
    client_a = app.test_client()
    client_b = app.test_client()

    assert client_a.get("/api/auth/me").status_code == 401
    sess_out = client_a.get("/api/auth/session")
    assert sess_out.status_code == 200
    assert sess_out.get_json() == {"authenticated": False, "user": None}
    assert login(client_a, "admin@irms.test", "wrong").status_code == 401

    reg = client_a.post(
        "/api/auth/register",
        json={
            "name": "Sam Student",
            "email": "sam@irms.test",
            "dept": "BCA",
            "password": "password123",
        },
    )
    assert reg.status_code == 201
    assert reg.get_json()["user"]["role"] == "reporter"

    # Second session signs in with original password
    assert login(client_b, "sam@irms.test", "password123").status_code == 200
    assert client_b.get("/api/auth/me").status_code == 200

    # Password change revokes client_b while keeping client_a signed in
    upd = client_a.put(
        "/api/auth/profile",
        json={
            "name": "Sam Updated",
            "dept": "MCA",
            "currentPassword": "password123",
            "newPassword": "newpassword456",
        },
    )
    assert upd.status_code == 200
    assert client_a.get("/api/auth/me").status_code == 200
    sess_in = client_a.get("/api/auth/session")
    assert sess_in.status_code == 200
    assert sess_in.get_json()["authenticated"] is True
    assert client_b.get("/api/auth/me").status_code == 401

    # Logout revokes session_version server-side (copied cookie stops working)
    assert login(client_b, "sam@irms.test", "newpassword456").status_code == 200
    assert client_b.get("/api/auth/me").status_code == 200
    lo = client_a.post("/api/auth/logout")
    assert lo.status_code == 200
    assert "cookies" in lo.headers.get("Clear-Site-Data", "")
    assert client_a.get("/api/auth/me").status_code == 401
    assert client_b.get("/api/auth/me").status_code == 401
    assert login(client_a, "sam@irms.test", "newpassword456").status_code == 200


def test_rate_limiting_login_and_contact(tmp_path):
    reset_rate_limits()
    limited_app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": "",
            "DATABASE_PATH": str(tmp_path / "rl.db"),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "SECRET_KEY": "rl-secret",
            "DISABLE_RATE_LIMIT": False,
        }
    )
    c = limited_app.test_client()
    for _ in range(10):
        assert login(c, "nobody@irms.test", "wrongpw").status_code == 401
    assert login(c, "nobody@irms.test", "wrongpw").status_code == 429

    for _ in range(5):
        assert (
            c.post(
                "/api/contact",
                json={
                    "fullName": "Spammer",
                    "email": "s@example.com",
                    "subject": "Hi",
                    "message": "Hello",
                },
            ).status_code
            == 201
        )
    assert (
        c.post(
            "/api/contact",
            json={
                "fullName": "Spammer",
                "email": "s@example.com",
                "subject": "Hi",
                "message": "Hello",
            },
        ).status_code
        == 429
    )


def test_rbac_transitions_date_and_like_escape(client):
    assert login(client, "user@irms.test", "user123").status_code == 200
    res = client.get("/api/incidents")
    assert res.status_code == 200
    ids = {i["id"] for i in res.get_json()["incidents"]}
    assert ids == {1001, 1003, 1005}
    assert res.get_json()["total"] == 3

    # Wildcard '%' must not match all incidents
    like_res = client.get("/api/incidents?q=%25")
    assert like_res.status_code == 200
    assert like_res.get_json()["incidents"] == []

    # Invalid ISO date rejected
    bad_date = client.post(
        "/api/incidents",
        json={
            "title": "Bad date",
            "category": "Other",
            "priority": "Low",
            "incidentDate": "not-a-date",
            "location": "Lab 1",
            "description": "Testing date check",
        },
    )
    assert bad_date.status_code == 400

    # Reporter isolation & auth checks
    assert client.get("/api/incidents/1002").status_code == 403
    assert client.patch("/api/incidents/1001", json={"status": "Closed"}).status_code == 403
    assert client.get("/api/users").status_code == 403
    assert client.get("/api/contact").status_code == 403

    # Officer workflow transition enforcement
    assert login(client, "officer@irms.test", "officer123").status_code == 200
    # Cannot jump Closed (1005) directly to In Progress
    assert client.patch("/api/incidents/1005", json={"status": "In Progress"}).status_code == 400
    # Cannot set Assigned on unassigned incident (1001) without assignedTo
    assert client.patch("/api/incidents/1001", json={"status": "Assigned"}).status_code == 400

    patch_res = client.patch(
        "/api/incidents/1001",
        json={"status": "In Progress", "assignedTo": 2, "note": "Cones placed."},
    )
    assert patch_res.status_code == 200
    updated = patch_res.get_json()["incident"]
    assert updated["status"] == "In Progress"
    assert updated["assignedTo"] == 2
    assert any("Cones placed." in t["text"] for t in updated["timeline"])

    # Pagination
    paged = client.get("/api/incidents?limit=2&offset=0").get_json()
    assert len(paged["incidents"]) == 2
    assert paged["total"] == 5

    # Officer cannot delete incidents or manage users
    assert client.delete("/api/incidents/1001").status_code == 403
    assert client.post("/api/users", json={"name": "X"}).status_code == 403


def test_evidence_magic_bytes_and_safe_headers(app, client):
    assert login(client, "user@irms.test", "user123").status_code == 200

    # Spoofed extension with HTML contents rejected
    spoof = client.post(
        "/api/incidents",
        data={
            "title": "Spoofed",
            "category": "Other",
            "priority": "Low",
            "incidentDate": "2026-09-20",
            "location": "Lab 1",
            "description": "Trying disguised script",
            "evidenceFile": (io.BytesIO(b"<script>alert(1)</script>"), "evil.png"),
        },
        content_type="multipart/form-data",
    )
    assert spoof.status_code == 400

    # Reject file > 4 MB (Vercel body limit safe cap)
    oversized = client.post(
        "/api/incidents",
        data={
            "title": "Big file",
            "category": "Other",
            "priority": "Low",
            "incidentDate": "2026-09-20",
            "location": "Lab 1",
            "description": "Testing oversized upload",
            "evidenceFile": (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"x" * (4 * 1024 * 1024 + 2)), "huge.png"),
        },
        content_type="multipart/form-data",
    )
    assert oversized.status_code == 413

    # Exact 4 MB file with multipart form fields succeeds (4.25 MB body headroom)
    exact_4mb = b"\x89PNG\r\n\x1a\n" + b"x" * (4 * 1024 * 1024 - 8)
    assert len(exact_4mb) == 4 * 1024 * 1024
    ok_exact = client.post(
        "/api/incidents",
        data={
            "title": "Exact 4MB",
            "category": "Other",
            "priority": "Low",
            "incidentDate": "2026-09-20",
            "location": "Lab 1",
            "description": "Exact boundary upload test with metadata.",
            "evidenceFile": (io.BytesIO(exact_4mb), "exact.png"),
        },
        content_type="multipart/form-data",
    )
    assert ok_exact.status_code == 201

    # INCIDENT_SELECT must not fetch evidence_data BLOB on list/detail queries
    assert "evidence_data" not in INCIDENT_SELECT
    assert "i.*" not in INCIDENT_SELECT

    # Valid PNG upload stored directly in database
    png_bytes = b"\x89PNG\r\n\x1a\nfake"
    ok_png = client.post(
        "/api/incidents",
        data={
            "title": "Broken window",
            "category": "Property Damage",
            "priority": "High",
            "incidentDate": "2026-09-20",
            "location": "Block A",
            "description": "Window pane cracked.",
            "evidenceFile": (io.BytesIO(png_bytes), "window.png"),
        },
        content_type="multipart/form-data",
    )
    assert ok_png.status_code == 201
    png_inc = ok_png.get_json()["incident"]
    png_url = png_inc["evidenceUrl"]
    with app.app_context():
        db_row = get_db().execute(
            "SELECT evidence_mime, evidence_data FROM incidents WHERE id = ?",
            (png_inc["id"],),
        ).fetchone()
        assert db_row["evidence_mime"] == "image/png"
        assert bytes(db_row["evidence_data"]) == png_bytes

    dl_png = client.get(png_url)
    assert dl_png.status_code == 200
    assert dl_png.data == png_bytes
    assert dl_png.headers.get("X-Content-Type-Options") == "nosniff"
    assert dl_png.headers.get("Cache-Control") == "no-store"
    assert "sandbox" in dl_png.headers.get("Content-Security-Policy", "")

    # Valid PDF upload served as attachment
    ok_pdf = client.post(
        "/api/incidents",
        data={
            "title": "Inspection report",
            "category": "Safety Hazard",
            "priority": "Medium",
            "incidentDate": "2026-09-20",
            "location": "Block B",
            "description": "Attached PDF report.",
            "evidenceFile": (io.BytesIO(b"%PDF-1.7\n%fake"), "report.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert ok_pdf.status_code == 201
    pdf_url = ok_pdf.get_json()["incident"]["evidenceUrl"]
    dl_pdf = client.get(pdf_url)
    assert dl_pdf.status_code == 200
    assert "attachment" in dl_pdf.headers.get("Content-Disposition", "")
    assert "sandbox" in dl_pdf.headers.get("Content-Security-Policy", "")
    assert dl_pdf.headers.get("Cache-Control") == "no-store"

    # Other reporter cannot download evidence
    assert login(client, "nyan@irms.test", "nyan123").status_code == 200
    assert client.get(png_url).status_code == 403


def test_public_summary_privacy_and_user_soft_disable(client):
    # Public summary omits live Critical/priority posture counts
    pub = client.get("/api/reports/public-summary")
    assert pub.status_code == 200
    pub_json = pub.get_json()
    assert pub_json["total"] == 5
    assert "critical" not in pub_json
    assert "byPriority" not in pub_json
    assert "incidents" not in pub_json

    # Authenticated summary includes critical & priority scoped to reporter
    assert login(client, "user@irms.test", "user123").status_code == 200
    priv = client.get("/api/reports/summary").get_json()
    assert priv["total"] == 3
    assert "critical" in priv
    assert "byPriority" in priv

    # Admin deletes user WITH incidents -> soft-disabled, incidents preserved!
    assert login(client, "admin@irms.test", "admin123").status_code == 200
    del_with_inc = client.delete("/api/users/3")
    assert del_with_inc.status_code == 200
    assert del_with_inc.get_json()["action"] == "disabled"
    assert client.get("/api/incidents/1001").status_code == 200

    # Disabled user cannot log in
    assert login(client, "user@irms.test", "user123").status_code == 401

    # Admin creates & hard-deletes user with zero incidents
    created = client.post(
        "/api/users",
        json={
            "name": "Temp Staff",
            "email": "temp@irms.test",
            "dept": "Security",
            "role": "officer",
            "password": "secret123",
        },
    )
    assert created.status_code == 201
    new_uid = created.get_json()["user"]["id"]
    assert client.delete("/api/users/1").status_code == 400
    hard_del = client.delete(f"/api/users/{new_uid}")
    assert hard_del.status_code == 200
    assert hard_del.get_json()["action"] == "deleted"


def test_ip_rate_limiting_across_distinct_emails(tmp_path):
    reset_rate_limits()
    ip_app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": "",
            "DATABASE_PATH": str(tmp_path / "ip_rl.db"),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "SECRET_KEY": "ip-rl-secret",
            "DISABLE_RATE_LIMIT": False,
        }
    )
    c = ip_app.test_client()
    for i in range(30):
        assert login(c, f"user{i}@irms.test", "wrongpw").status_code == 401
    assert login(c, "user99@irms.test", "wrongpw").status_code == 429


def test_proxy_fix_https_origin_csrf(tmp_path):
    reset_rate_limits()
    proxy_app = create_app(
        {
            "TESTING": True,
            "TRUST_PROXY": True,
            "DATABASE_URL": "",
            "DATABASE_PATH": str(tmp_path / "proxy.db"),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "SECRET_KEY": "proxy-secret",
            "DISABLE_RATE_LIMIT": True,
        }
    )
    c = proxy_app.test_client()
    res = c.post(
        "/api/auth/login",
        json={"email": "admin@irms.test", "password": "admin123"},
        headers={
            "Host": "irms.vercel.app",
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "irms.vercel.app",
            "Origin": "https://irms.vercel.app",
        },
    )
    assert res.status_code == 200


def test_vercel_entrypoint_and_env_guards(tmp_path):
    env_fail = os.environ.copy()
    env_fail["VERCEL"] = "1"
    env_fail["VERCEL_ENV"] = "production"
    env_fail.pop("IRMS_SECRET_KEY", None)
    p_fail = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(PROJECT_ROOT)!r}); import index"],
        env=env_fail,
        capture_output=True,
        text=True,
    )
    assert p_fail.returncode != 0
    assert "IRMS_SECRET_KEY" in p_fail.stderr

    env_short = env_fail.copy()
    env_short["IRMS_SECRET_KEY"] = "short"
    p_short = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(PROJECT_ROOT)!r}); import index"],
        env=env_short,
        capture_output=True,
        text=True,
    )
    assert p_short.returncode != 0
    assert "32 characters" in p_short.stderr

    env_cfg = os.environ.copy()
    env_cfg["VERCEL"] = "1"
    env_cfg["VERCEL_ENV"] = "production"
    env_cfg["IRMS_SECRET_KEY"] = "a" * 64
    env_cfg.pop("DATABASE_URL", None)
    env_cfg.pop("POSTGRES_URL", None)
    env_cfg.pop("IRMS_SEED_DB", None)
    env_cfg.pop("IRMS_DATABASE_PATH", None)
    cfg_check = f"""
import sys
sys.path.insert(0, {str(BACKEND_DIR)!r})
from config import Config
assert Config.IS_VERCEL is True
assert Config.IS_PROD is True
assert Config.TRUST_PROXY is True
assert Config.SEED_ON_INIT is False
assert Config.SESSION_COOKIE_SECURE is True
assert Config.SESSION_COOKIE_NAME == '__Host-irms_session'
assert Config.DATABASE_PATH == '/tmp/irms.db'
assert Config.MAX_UPLOAD_BYTES == 4 * 1024 * 1024
assert Config.MAX_CONTENT_LENGTH == int(4.25 * 1024 * 1024)
print('OK')
"""
    p_cfg = subprocess.run([sys.executable, "-c", cfg_check], env=env_cfg, capture_output=True, text=True)
    assert p_cfg.returncode == 0, p_cfg.stderr

    env_boot = env_cfg.copy()
    env_boot["IRMS_DATABASE_PATH"] = str(tmp_path / "vercel_boot.db")
    boot_check = f"""
import sys
sys.path.insert(0, {str(PROJECT_ROOT)!r})
import index
c = index.app.test_client()
r_home = c.get('/', base_url='https://irms.vercel.app')
assert r_home.status_code == 200
assert 'max-age=' in r_home.headers.get('Strict-Transport-Security', '')
r_prot = c.get('/report-incident.html', base_url='https://irms.vercel.app', follow_redirects=False)
assert r_prot.status_code == 302
assert r_prot.headers.get('Cache-Control') == 'no-store'
r_api = c.post(
    '/api/auth/login',
    json={{'email': 'nobody@irms.test', 'password': 'wrong'}},
    headers={{'Host': 'irms.vercel.app', 'X-Forwarded-Proto': 'https', 'X-Forwarded-Host': 'irms.vercel.app', 'Origin': 'https://irms.vercel.app'}},
)
assert r_api.status_code == 401
r_health = c.get('/api/health', base_url='https://irms.vercel.app')
assert r_health.status_code == 200
assert r_health.get_json() == {{'status': 'ok', 'db': 'sqlite', 'seeded': False}}
print('OK')
"""
    p_boot = subprocess.run([sys.executable, "-c", boot_check], env=env_boot, capture_output=True, text=True)
    assert p_boot.returncode == 0, p_boot.stderr

    import json

    vercel_cfg = json.loads((PROJECT_ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert vercel_cfg.get("framework") == "flask"
    assert vercel_cfg["functions"]["index.py"].get("includeFiles") == "{frontend/**,database/**}"


def test_postgres_adapter_helpers():
    sql = "SELECT * FROM users WHERE email = ? AND name = 'a?b' AND status = ?"
    assert (
        _translate_sql_to_pg(sql)
        == "SELECT * FROM users WHERE email = %s AND name = 'a?b' AND status = %s"
    )
    script = "PRAGMA foreign_keys = ON;\nINSERT INTO t VALUES ('a;b');\nSELECT 1;"
    stmts = _split_sql_statements(script, skip_pragma=True)
    assert stmts == ["INSERT INTO t VALUES ('a;b')", "SELECT 1"]

    row = _PgRow(["id", "email"], [7, "a@b.test"])
    assert row["id"] == 7
    assert row[0] == 7
    assert row["email"] == "a@b.test"
    assert row[1] == "a@b.test"

    assert is_unique_violation(sqlite3.IntegrityError("UNIQUE constraint failed"))

    class _FakePgUnique(Exception):
        sqlstate = "23505"

    assert is_unique_violation(_FakePgUnique("duplicate key"))
    assert not is_unique_violation(RuntimeError("other error"))
