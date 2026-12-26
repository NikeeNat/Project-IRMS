<div align="center">

<h1>
  <img src="frontend/assets/logo-96.png" alt="IRMS logo" width="42" height="42" align="absmiddle">
  IRMS
</h1>

<p><strong>A lightweight, self-hosted incident reporting and triage system built with Flask, SQLite, and vanilla JavaScript.</strong></p>

<p>
  All image and icon assets total <strong>167.2 KB</strong>, the frontend has <strong>0 build dependencies</strong>, and the backend runs from one Python app.<br>
  3 user roles &middot; 6 lifecycle stages &middot; verified 4 MB uploads &middot; audit timeline &middot; public summary &middot; strict CSP.<br>
  No external CDN scripts, no bundler, no third-party trackers.
</p>

<p>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-00B87C?style=flat" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/backend-Flask-FF5C00?style=flat&logo=flask&logoColor=white" alt="Flask">
  <img src="https://img.shields.io/badge/database-SQLite_WAL-4A90E2?style=flat&logo=sqlite&logoColor=white" alt="SQLite WAL">
  <img src="https://img.shields.io/badge/frontend-Vanilla_JS-1F7A0D?style=flat&logo=javascript&logoColor=white" alt="Vanilla JS">
  <img src="https://img.shields.io/badge/tests-13_passed-2EA44F?style=flat" alt="13 tests passed">
</p>

<p>
  <a href="#running-locally">Run locally</a> &middot;
  <a href="#using-the-demo-accounts">Demo accounts</a> &middot;
  <a href="docs/api-contract.md">API contract</a> &middot;
  <a href="#running-tests">Tests</a> &middot;
  <a href="#production-deployment--scaling-guide">Production &amp; scaling</a> &middot;
  <a href="overhaulReport.md">Overhaul report</a>
</p>

<br>

<img src="docs/preview-home.png" alt="IRMS home page preview" width="100%">

</div>

<br>

IRMS is a web application for reporting, triaging, assigning, tracking, and resolving campus or workplace incidents. It started as a Bachelor of Computer Applications (BCA) student project at Lovely Professional University, Punjab, India, and runs on a small Flask + SQLite backend with plain HTML, CSS, and JavaScript on the frontend.

For the full history of bugs, security issues, and before-and-after fixes, see [overhaulReport.md](overhaulReport.md).

## What It Does

- **Three user roles:**
  - `reporter`: submits new incidents, attaches optional evidence, and views or tracks only their own reports.
  - `officer`: views all incidents, updates priority and lifecycle status, assigns active owners, and logs investigation notes on the timeline.
  - `admin`: has officer capabilities plus user management (add, disable, or delete accounts), incident deletion, and contact message review.
- **Incident lifecycle:** `New -> Under Review -> Assigned -> In Progress -> Resolved -> Closed`. The server enforces valid transitions and requires an active assignee when moving a report to `Assigned`.
- **Evidence uploads:** accepts PNG, JPG, GIF, WEBP, and PDF files up to 4 MB (sized to fit safely under Vercel's 4.5 MB request body limit). Files are checked server-side by magic bytes (not just file extension), stored in the database (`BLOB` in SQLite, `BYTEA` in PostgreSQL), and served with `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`, and a sandbox CSP. PDFs are forced to download as attachments.
- **Public analytics & support desk:** `/track-analyze.html` reads anonymized aggregate counts from `/api/reports/public-summary` (omitting reporter details, `critical` counts, and priority breakdowns). Contact messages go directly to the database for admin review.
- **Security defaults:** salted PBKDF2-SHA256 password hashing (1,000,000 iterations), HTTP-only `SameSite` session cookies (`__Host-` + `Secure` in production), server-side `session_version` revocation on logout/password change/disable, Fetch Metadata and `Origin` CSRF checks, strict CSP (`script-src 'self'; style-src 'self'`), server-side `302` redirects for protected HTML pages, and basic rate limiting on login, registration, and contact routes.

## Project Layout

```text
irms/
├── backend/
│   ├── app.py                # Flask entry point, CSP/security headers, static serving, auth redirects
│   ├── config.py             # Environment config (dev vs production)
│   ├── requirements.txt      # Python dependencies
│   ├── database/db.py        # SQLite connection helper, WAL mode, schema/seed init
│   ├── models/constants.py   # Roles, categories, priorities, transitions, serializers
│   ├── routes/
│   │   ├── auth.py           # Login, register, logout, current user, profile update
│   │   ├── auth_helpers.py   # Decorators, validation helpers, rate limiter
│   │   ├── incidents.py      # CRUD, filtering, pagination, timeline notes, evidence uploads
│   │   ├── reports.py        # Private and public summaries, contact form endpoints
│   │   └── users.py          # Admin user CRUD and soft-disable logic
│   ├── tests/test_api.py     # Pytest integration suite
│   └── uploads/              # Runtime evidence storage (gitignored except .gitkeep)
├── database/
│   ├── schema.sql            # Normalized schema and constraints
│   └── seed.sql              # Development seed data (auto-disabled in production)
├── docs/
│   ├── api-contract.md       # REST endpoint reference
│   ├── demo-accounts.md      # Seeded dev account list
│   └── requirements.md       # Functional and non-functional requirements
├── frontend/
│   ├── *.html                # 16 static pages (public, auth, workspace, 404)
│   ├── components/           # Shared header, footer, and CTA band partials
│   ├── CSS/                  # Design tokens, layout, page styles, responsive rules
│   ├── JS/                   # Vanilla JS API client, auth helpers, validation, page scripts
│   └── assets/               # Optimized images and unified SVG icon sprite
├── LICENSE
├── overhaulReport.md
└── README.md
```

## Running Locally

### Prerequisites
- Python 3.10 or newer (tested on Python 3.14)
- `pip` and `venv`

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe backend/app.py
```

### macOS / Linux (Bash)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
python backend/app.py
```

Open `http://127.0.0.1:5000` in your browser. On first launch in development, Flask creates `backend/database/irms.db`, runs `database/schema.sql`, and seeds the sample users and incidents from `database/seed.sql`.

Do not open `frontend/index.html` directly from disk using `file://`. The header, footer, and API requests require the Flask server to run.

## Using the Demo Accounts

These accounts are created only when `IRMS_SEED_DB=1` (default in development) and are automatically disabled when `IRMS_ENV=production`:

| Role | Name | Email | Password | Department |
|---|---|---|---|---|
| `admin` | Admin User | `admin@irms.test` | `admin123` | Administration |
| `officer` | Officer Sipho | `officer@irms.test` | `officer123` | Safety |
| `reporter` | Nicole Moyo | `user@irms.test` | `user123` | Computer Applications |
| `reporter` | Nyan Tiawon | `nyan@irms.test` | `nyan123` | Computer Applications |

Suggested walkthrough:
1. Open `http://127.0.0.1:5000` while signed out and click **Report**. You should land straight on the sign-in screen with no flash of the report form.
2. Sign in as `user@irms.test` / `user123` to submit a new incident with an image or PDF attachment, then check **Incidents** to confirm you only see your own reports.
3. Sign out and sign in as `officer@irms.test` / `officer123` to review all incidents, move statuses through allowed transitions, assign an active owner, and add timeline notes.
4. Sign in as `admin@irms.test` / `admin123` to open **Admin**, manage accounts (notice users who own incidents are disabled instead of hard-deleted), and view submitted contact messages.

To reset the local dev database, stop the server, delete `backend/database/irms.db`, and start the server again.

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_api.py -v
```

On macOS/Linux with the virtual environment activated:

```bash
pytest backend/tests/test_api.py -v
```

The suite covers 13 integration and unit tests:
- Security headers, CSP, path traversal protection, `/api` 404 behavior, and custom `404.html`
- Server-side `302` redirects and `Cache-Control: no-store` on protected HTML pages
- CSRF protection via `Sec-Fetch-Site` and `Origin` checks
- Malformed JSON handling and server-side field length limits
- Login, registration, logout, profile updates, password changes, and `session_version` revocation
- Rate limiting on login and contact endpoints
- Role-based access control, incident lifecycle transition rules, ISO date checks, and escaped SQL `LIKE` searches
- Evidence upload magic-byte verification and safe download headers
- Public summary privacy filtering and soft-disable on user deletion
- IP-level login rate limiting across distinct emails
- `ProxyFix` HTTPS `Origin` CSRF validation
- Vercel root `index.py` entrypoint cold start, `/tmp` fallback, and fail-fast secret guards
- PostgreSQL SQL placeholder translation, script splitting, and row-adapter indexing

GitHub Actions CI is configured in [.github/workflows/tests.yml](.github/workflows/tests.yml) and runs these tests along with fresh SQLite checks, production boot checks, JS syntax checks, and frontend link/CSP hygiene checks on every push and pull request. Once pushed to GitHub, you can swap the static `tests` badge at the top of this README for your live CI badge:

```markdown
![CI](https://github.com/<your-username>/<your-repo>/actions/workflows/tests.yml/badge.svg)
```

## Pushing to Git

Check `.gitignore` before committing. It already excludes:
- `.venv/`, `__pycache__/`, `*.pyc`, `*.pyo`, `.pytest_cache/`
- `.DS_Store`
- `backend/database/*.db` (local SQLite runtime database)
- `backend/uploads/*` (keeps `backend/uploads/.gitkeep`)

Standard first push:

```bash
git init
git add .
git status   # verify no .db files, uploads, or secrets are staged
git commit -m "Initial hardened IRMS release"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

Never commit `IRMS_SECRET_KEY`, production `.env` files, real user uploads, or production database backups.

## Production Deployment & Scaling Guide

Flask's built-in development server (`python backend/app.py`) is only for local use.

### Deploying on Vercel

The repository includes a root WSGI entrypoint (`index.py`), root `requirements.txt`, `.python-version` (`3.12`), `vercel.json`, and `.vercelignore` so Vercel detects and deploys IRMS with zero manual build commands.

1. **Import the repository:** In Vercel, import your GitHub repo (`Project-IRMS`). Leave the Build Command and Output Directory blank; Vercel picks up `index.py` automatically.
2. **Attach PostgreSQL (recommended):** Open the **Storage** tab or Vercel Marketplace, add **Neon** (free tier Postgres), and connect it to the project. Vercel injects `DATABASE_URL` automatically. Both `DATABASE_URL` and `POSTGRES_URL` are supported (`postgres://` URLs are normalized to `postgresql://`), and tables are created automatically on first request.
3. **Set `IRMS_SECRET_KEY`:** In **Settings -> Environment Variables**, add `IRMS_SECRET_KEY` for **Production** (required; the app refuses to boot without it) and **Preview** (recommended so cold starts keep valid sessions). Generate a value with:
   ```bash
   python3 -c "import secrets; print(secrets.token_hex(32))"
   ```
4. **Demo seeding warning (`IRMS_SEED_DB`):** On Vercel, `IRMS_SEED_DB` defaults to `0` so the public internet cannot sign in with `admin@irms.test` / `admin123`. If you temporarily need the four demo accounts for a live presentation or grading, set `IRMS_SEED_DB=1`, deploy, then **remove `IRMS_SEED_DB` (or set it back to `0`) and change all demo passwords** afterward.
5. **Ephemeral `/tmp` fallback:** If no `DATABASE_URL` is set on Vercel, the app falls back to `/tmp/irms.db`. `/tmp` is writable only for the lifetime of a single serverless instance and data resets on cold starts, so only use that mode for quick smoke tests.
6. **Upload size & rate limiting notes:** Uploads are capped at **4 MB** and stored directly in the database so they stay under Vercel's 4.5 MB function request body limit and require no Blob store. The built-in rate limiter keeps counters in memory per serverless instance; for strict cross-instance protection on a high-traffic site, add Vercel Firewall rules or an Upstash Redis limiter.

### 1. Required Environment Variables (Self-Hosted)

| Variable | Value in Production | Purpose |
|---|---|---|
| `IRMS_ENV` | `production` | Enables `__Host-irms_session` (`Secure` cookie), HSTS, and disables automatic demo seeding |
| `IRMS_SECRET_KEY` | Random 32+ byte hex string | Required for signing session cookies. Generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `IRMS_DATABASE_PATH` | Persistent path outside the repo | Keeps SQLite data separate from code deploys (for example `/var/lib/irms/irms.db`) |
| `IRMS_UPLOAD_FOLDER` | Persistent path outside the repo | Stores evidence files safely across redeploys (for example `/var/lib/irms/uploads`) |
| `IRMS_SEED_DB` | `0` | Ensures demo accounts are never inserted in production |
| `IRMS_DEBUG` | `0` | Never enable Werkzeug debugger in production |

### 2. Run Behind a Production WSGI Server & HTTPS Reverse Proxy

On Linux, install `gunicorn` and bind to localhost behind Nginx or Caddy:

```bash
pip install gunicorn
export IRMS_ENV=production
export IRMS_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export IRMS_DATABASE_PATH="/var/lib/irms/irms.db"
export IRMS_UPLOAD_FOLDER="/var/lib/irms/uploads"
gunicorn --chdir backend "app:create_app()" --bind 127.0.0.1:8000 --workers 2 --threads 4 --timeout 60
```

On Windows servers, use `waitress` instead of `gunicorn`:

```powershell
pip install waitress
waitress-serve --listen=127.0.0.1:8000 --call --chdir=backend app:create_app
```

In your reverse proxy (Nginx, Caddy, Cloudflare Tunnel, etc.):
- Terminate TLS (HTTPS). Without HTTPS, browsers will refuse to send the `__Host-` `Secure` session cookie.
- Set `client_max_body_size 5m;` (slightly above the app's 4 MB upload cap).
- Forward `Host`, `X-Forwarded-Proto`, and `X-Forwarded-For` headers, and wrap the Flask app in Werkzeug's `ProxyFix` when running behind a trusted proxy so `request.scheme` and client IPs reflect the real request.
- Serve `frontend/` static files directly from the proxy or CDN with cache headers if traffic grows, while keeping `Cache-Control: no-store` on `/api/*` and protected HTML pages.

### 3. First Production Admin Account

Because `IRMS_SEED_DB=0` skips `seed.sql` in production, create the first admin account manually via Python against your production database path:

```bash
python3 -c "
import os, sys
sys.path.insert(0, 'backend')
from werkzeug.security import generate_password_hash
from app import create_app
from database.db import get_db
from models import utc_now_iso

app = create_app({'SEED_ON_INIT': False})
with app.app_context():
    db = get_db()
    db.execute(
        'INSERT INTO users (name, email, password_hash, role, dept, created_at) VALUES (?, ?, ?, ?, ?, ?)',
        ('Admin Name', 'admin@yourdomain.edu', generate_password_hash(os.environ['ADMIN_PASSWORD']), 'admin', 'Administration', utc_now_iso())
    )
    db.commit()
"
```

### 4. Scaling Beyond a Single Server

The current stack works well for a single department, campus pilot, or class project (SQLite in WAL mode handles moderate concurrent reads and light writes cleanly). If usage grows across multiple workers or servers, replace these three single-process pieces first:

1. **Database:** Migrate from SQLite to PostgreSQL (using `psycopg` and SQLAlchemy or connection pooling). SQLite only allows one writer at a time and cannot be shared safely across multiple container replicas.
2. **Rate limiting:** The limiter in `backend/routes/auth_helpers.py` stores timestamps in process memory. Move rate limiting to Redis (`flask-limiter` with a Redis URI) or enforce it at the reverse proxy/CDN edge (Nginx `limit_req`, Caddy, Cloudflare).
3. **File uploads:** Move evidence files off local disk to S3-compatible object storage (AWS S3, Cloudflare R2, MinIO) and serve downloads through short-lived signed URLs or a separate non-cookie download domain.
4. **Backups & monitoring:** Schedule automated daily backups of the database and uploads folder (test restores periodically), enable structured access/error logging, and run `GET /api/reports/public-summary` as a simple uptime check.

## License

MIT License. Copyright (c) 2026 Lovely Professional University, Punjab, India. See [LICENSE](LICENSE).
