import os
import sys
import threading
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from urllib.parse import quote  # noqa: E402

from flask import Flask, jsonify, make_response, redirect, request, send_from_directory  # noqa: E402
from werkzeug.exceptions import RequestEntityTooLarge  # noqa: E402
from werkzeug.middleware.proxy_fix import ProxyFix  # noqa: E402

from config import Config, FRONTEND_DIR  # noqa: E402
from database.db import close_db, init_db  # noqa: E402
from routes.auth import auth_bp  # noqa: E402
from routes.auth_helpers import get_current_user  # noqa: E402
from routes.incidents import incidents_bp  # noqa: E402
from routes.reports import reports_bp  # noqa: E402
from routes.users import users_bp  # noqa: E402

PROTECTED_PAGES = frozenset(
    {
        "dashboard.html",
        "incidents.html",
        "incident-details.html",
        "report-incident.html",
        "reports.html",
        "profile.html",
    }
)
ADMIN_ONLY_PAGES = frozenset({"admin.html"})
PUBLIC_ONLY_WHEN_SIGNED_OUT = frozenset(
    {
        "index.html",
        "about.html",
        "guidelines.html",
        "track-analyze.html",
        "contact.html",
        "privacy.html",
        "login.html",
        "register.html",
    }
)

CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)


def create_app(test_config=None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    if app.config.get("TRUST_PROXY"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    seed_db = app.config.get("SEED_ON_INIT", True)
    lazy_init = bool(app.config.get("IS_VERCEL") and not app.config.get("TESTING"))
    db_state = {"initialized": False}
    db_lock = threading.Lock()
    if not lazy_init:
        init_db(app, seed=seed_db)
        db_state["initialized"] = True

    app.teardown_appcontext(close_db)

    app.register_blueprint(auth_bp)
    app.register_blueprint(incidents_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(reports_bp)

    if lazy_init:
        _static_prefixes = ("/CSS/", "/JS/", "/assets/", "/components/")

        @app.before_request
        def ensure_db_initialized():
            if db_state["initialized"] or request.path.startswith(_static_prefixes):
                return
            with db_lock:
                if not db_state["initialized"]:
                    init_db(app, seed=seed_db)
                    db_state["initialized"] = True

    @app.before_request
    def csrf_fetch_metadata_guard():
        if request.path.startswith("/api/") and request.method in (
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
        ):
            fetch_site = request.headers.get("Sec-Fetch-Site")
            if fetch_site == "cross-site":
                return jsonify({"error": "Cross-site request blocked."}), 403
            origin = request.headers.get("Origin")
            if origin:
                expected_origin = f"{request.scheme}://{request.host}"
                if origin != expected_origin:
                    return jsonify({"error": "Invalid request origin."}), 403

    @app.after_request
    def apply_security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        resp.headers.setdefault(
            "Permissions-Policy", "camera=(), geolocation=(), microphone=()"
        )
        resp.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        resp.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        resp.headers.setdefault("Content-Security-Policy", CSP_POLICY)
        resp.headers.setdefault("Vary", "Sec-Fetch-Dest, Sec-Fetch-Mode, Sec-Fetch-Site")

        if app.config.get("IS_PROD") or app.config.get("IS_HTTPS"):
            resp.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )

        if request.path.startswith(
            ("/api/auth", "/api/incidents", "/api/users", "/api/contact")
        ):
            resp.headers["Cache-Control"] = "no-store"

        return resp

    @app.errorhandler(RequestEntityTooLarge)
    def handle_too_large(e):
        return jsonify({"error": "File exceeds the 4 MB limit."}), 413

    @app.errorhandler(404)
    def handle_404(e):
        if request.path.startswith("/api"):
            return jsonify({"error": "Endpoint not found."}), 404
        return send_from_directory(str(FRONTEND_DIR), "404.html"), 404

    @app.errorhandler(405)
    def handle_405(e):
        if request.path.startswith("/api"):
            return jsonify({"error": "Method not allowed."}), 405
        return ("Method Not Allowed", 405)

    @app.errorhandler(500)
    def handle_500(e):
        if request.path.startswith("/api"):
            return jsonify({"error": "Internal server error."}), 500
        return ("Internal Server Error", 500)

    @app.get("/api/health")
    def health():
        db_mode = "postgres" if app.config.get("DATABASE_URL") else "sqlite"
        has_users = False
        try:
            from database.db import get_db

            has_users = (
                get_db().execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0
            )
        except Exception:
            return jsonify({"status": "error", "db": db_mode}), 503
        return (
            jsonify(
                {
                    "status": "ok",
                    "db": db_mode,
                    "seeded": has_users,
                }
            ),
            200,
        )

    def _redirect_no_store(location: str):
        resp = make_response(redirect(location))
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/")
    def index():
        if get_current_user() is not None:
            return _redirect_no_store("/dashboard.html")
        resp = make_response(send_from_directory(str(FRONTEND_DIR), "index.html"))
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/<path:filename>")
    def frontend_files(filename: str):
        if filename == "api" or filename.startswith("api/"):
            return jsonify({"error": "Endpoint not found."}), 404
        frontend_root = FRONTEND_DIR.resolve()
        target = (frontend_root / filename).resolve()
        if not target.is_relative_to(frontend_root) or not target.is_file():
            return send_from_directory(str(frontend_root), "404.html"), 404

        if filename in PROTECTED_PAGES or filename in ADMIN_ONLY_PAGES:
            user = get_current_user()
            if user is None:
                qs = request.query_string.decode("utf-8", errors="ignore")
                back = f"{filename}?{qs}" if qs else filename
                return _redirect_no_store(f"/login.html?redirect={quote(back, safe='')}")
            if filename in ADMIN_ONLY_PAGES and user["role"] != "admin":
                return _redirect_no_store("/dashboard.html?notice=forbidden")
            resp = make_response(send_from_directory(str(frontend_root), filename))
            resp.headers["Cache-Control"] = "no-store"
            return resp

        if filename in PUBLIC_ONLY_WHEN_SIGNED_OUT:
            if get_current_user() is not None:
                return _redirect_no_store("/dashboard.html")
            resp = make_response(send_from_directory(str(frontend_root), filename))
            resp.headers["Cache-Control"] = "no-store"
            return resp

        return send_from_directory(str(frontend_root), filename)

    return app


if __name__ == "__main__":
    application = create_app()
    debug_mode = os.environ.get("IRMS_DEBUG", "0").strip() == "1"
    application.run(host="127.0.0.1", port=5000, debug=debug_mode)
