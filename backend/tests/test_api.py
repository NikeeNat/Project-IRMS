import os
import tempfile
import io
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Keep automated tests completely separate from production.
os.environ["DATABASE_URL"] = ""
os.environ["IRMS_ENV"] = "development"
os.environ["IRMS_DATABASE_PATH"] = str(
    Path(tempfile.mkdtemp()) / "import_test.db"
)

from app import create_app  # noqa: E402
from routes.auth_helpers import reset_rate_limits  # noqa: E402
from app import create_app  # noqa: E402
from routes.auth_helpers import reset_rate_limits  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    reset_rate_limits()
    db_path = tmp_path / "test_irms.db"
    upload_dir = tmp_path / "uploads"
    test_app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": "",
            "IS_PROD": False,
            "SEED_ON_INIT": True,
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
    assert client_b.get("/api/auth/me").status_code == 401

    # Logout sends Clear-Site-Data
    lo = client_a.post("/api/auth/logout")
    assert lo.status_code == 200
    assert "cookies" in lo.headers.get("Clear-Site-Data", "")
    assert client_a.get("/api/auth/me").status_code == 401
    assert login(client_a, "sam@irms.test", "newpassword456").status_code == 200


def test_rate_limiting_login_and_contact(tmp_path):
    reset_rate_limits()
    limited_app = create_app(
        {
            "TESTING": True,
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


def test_evidence_magic_bytes_and_safe_headers(client):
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

    # Reject file > 5 MB
    oversized = client.post(
        "/api/incidents",
        data={
            "title": "Big file",
            "category": "Other",
            "priority": "Low",
            "incidentDate": "2026-09-20",
            "location": "Lab 1",
            "description": "Testing oversized upload",
            "evidenceFile": (io.BytesIO(b"x" * (5 * 1024 * 1024 + 10)), "huge.png"),
        },
        content_type="multipart/form-data",
    )
    assert oversized.status_code == 413

    # Valid PNG upload
    ok_png = client.post(
        "/api/incidents",
        data={
            "title": "Broken window",
            "category": "Property Damage",
            "priority": "High",
            "incidentDate": "2026-09-20",
            "location": "Block A",
            "description": "Window pane cracked.",
            "evidenceFile": (io.BytesIO(b"\x89PNG\r\n\x1a\nfake"), "window.png"),
        },
        content_type="multipart/form-data",
    )
    assert ok_png.status_code == 201
    png_url = ok_png.get_json()["incident"]["evidenceUrl"]
    dl_png = client.get(png_url)
    assert dl_png.status_code == 200
    assert dl_png.headers.get("X-Content-Type-Options") == "nosniff"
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
