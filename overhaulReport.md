# IRMS Overhaul Report: Before and After Analysis

This report records how the IRMS (Incident Report Management System) project by Nathaniel moved from an empty-backend browser prototype to a working, security-hardened, tested full-stack application. It is based on the original `First_Report.md` snapshot, the full static security audit (`findings.md`), and the follow-up engineering, UI, redirect, and cleanup passes.

## Timeline Summary

1. **Initial state (documented in `First_Report.md`):** Static HTML/CSS/JS frontend talking to hardcoded arrays and `localStorage`. Every Python file in `backend/`, both SQL files in `database/`, and the main docs were `0` bytes.
2. **Phase 1 - Full-stack build:** Created the SQLite schema, hashed seed data, Flask REST API, real file uploads, authentication, role-based access control, validation fixes, and initial `pytest` suite (`5/5` passing).
3. **Phase 2 - SAST and engineering remediation:** Fixed 20 security findings, hardened cookies/CSRF/CSP/upload verification, switched SQLite to WAL mode, replaced `ON DELETE CASCADE` with `ON DELETE RESTRICT` + soft-disable, eliminated silent JS errors, shrunk `3.45 MB` of PNGs down to `167.2 KB`, and grew the test suite to `8/8`.
4. **Phase 3 - UI rebuild, motion, and redirect bug fix:** Replaced the mismatched early theme with a crisp orange/ink/light industrial layout, fixed WCAG AA contrast (`4.62:1` to `19.29:1`), added cross-document view transitions and directional left/right/up scroll reveals, fixed the flash of protected pages via server-side `302` redirects (`9/9` tests passing), equalized header buttons, and removed dead files, icons, imports, and CSS.

---

## Before and After Analysis

### 1. Backend and Database Implementation

- **Problem:** Every file under `backend/` (`app.py`, `config.py`, `requirements.txt`, `database/db.py`, `models/`, `routes/*`) and `database/` (`schema.sql`, `seed.sql`) was `0` bytes. All data lived inside browser `localStorage` and in-memory JS arrays.
- **Damage:** Nothing persisted across devices or browsers, refreshing wiped user edits, no real authentication existed, and opening HTML pages via `file://` broke header/footer loading because of CORS restrictions.
- **Why it existed:** The project started as a frontend-first student UI prototype before the server layer was written.
- **Solution:** Build a complete Flask + SQLite backend that serves both the `/api/*` endpoints and the static `frontend/` pages from one origin.
- **How it was remediated:** Authored `database/schema.sql` (normalized `users`, `incidents`, `incident_timeline`, `contact_messages` with foreign keys and `CHECK` constraints), `database/seed.sql` (PBKDF2-SHA256 hashed passwords), `backend/app.py`, `backend/config.py`, `backend/database/db.py` (WAL mode + `busy_timeout = 5000`), and five route modules under `backend/routes/`.
- **Benefit:** One command launches a real multi-user web app with durable server-side storage, clean local hosting, and zero CORS hacks.

### 2. Plaintext Passwords, Client-Trusted Auth, and Forged Session Risk

- **Problem:** Early `mock-data.js` shipped plaintext passwords to every browser and `auth.js` trusted `localStorage.getItem('irms_user')`. After the first Flask backend was built, `config.py` still had a hardcoded fallback `SECRET_KEY` and `app.py` ran with unconditional `debug=True`.
- **Damage:** Any visitor could read demo passwords, edit `role` to `"admin"` in DevTools, forge Flask signed session cookies if the source was known, or hit the Werkzeug interactive debugger if exposed on a network.
- **Why it existed:** Convenience shortcuts during early prototyping and initial local server setup.
- **Solution:** Move all password storage to salted server-side hashes, fail fast on missing production secrets, lock down debug mode, and add revocable sessions.
- **How it was remediated:** Switched to `werkzeug.security` `pbkdf2:sha256` (1,000,000 iterations), generated CSPRNG secrets in dev while requiring `IRMS_SECRET_KEY` in production, changed debug to opt-in (`IRMS_DEBUG=1`), enabled `__Host-irms_session` with `Secure` + `HttpOnly` + `SameSite` in production, and added a `session_version` column checked on every authenticated request so logout, password changes, and account disables revoke old cookies.
- **Benefit:** Users cannot impersonate admins, stolen or stale sessions stop working immediately after password changes or disablement, and development defaults cannot accidentally leak into production.

### 3. Flash of Protected Pages Before Login Redirect

- **Problem:** Clicking **Report** (or visiting `/dashboard.html`, `/incidents.html`, `/admin.html`, `/profile.html`, `/reports.html`, or `/incident-details.html`) while signed out briefly flashed the full protected page before redirecting to `login.html`.
- **Damage:** Jarring visual flicker, wasted requests for header/footer partials, and `@view-transition` could capture a snapshot of the protected form during navigation.
- **Why it existed:** Flask served protected HTML files statically with HTTP `200`, and `layout.js` waited for four parallel fetches (`header.html`, `cta-band.html`, `footer.html`, `/api/auth/me`) before `Auth.requireAuth()` finally ran on the client.
- **Solution:** Gate protected HTML routes on the server before any HTML leaves Flask, and mark protected responses `no-store`.
- **How it was remediated:** Added `PROTECTED_PAGES` and `ADMIN_ONLY_PAGES` checks inside `frontend_files()` in `backend/app.py` using `get_current_user()`. Signed-out requests return an immediate `302` to `/login.html?redirect=<target>` (preserving query strings such as `?id=1001`). Non-admins requesting `/admin.html` redirect to `/dashboard.html?notice=forbidden`. Kept client-side `Auth.requireAuth()` as a backup if a session expires mid-session.
- **Benefit:** Signed-out visitors never receive or see protected markup, query deep links survive login, and pressing Back after logout never flashes a cached report form.

### 4. Broken RBAC, Public Data Exposure, and Audit Trail Destruction

- **Problem:** Early frontend pages fetched the entire global incident list for every role, `/api/reports/public-summary` exposed exact `critical` and priority breakdowns to unauthenticated callers, and `incidents.reporter_id` used `ON DELETE CASCADE`.
- **Damage:** Reporters could see other students' private reports, public callers could inspect how many critical security incidents were open, and deleting a user silently erased every incident they ever reported while leaving orphaned evidence files on disk.
- **Why it existed:** Early pages reused one list call everywhere, and the initial schema favored quick deletion over audit retention.
- **Solution:** Scope every query by role on the server, trim public summary data to safe totals, and preserve incident history when removing accounts.
- **How it was remediated:** Enforced `login_required`, `roles_required`, and ownership checks across all incident endpoints; removed `critical` and `byPriority` from `/api/reports/public-summary`; changed `incidents.reporter_id` to `ON DELETE RESTRICT`; and updated `DELETE /api/users/<id>` to soft-disable accounts (`disabled_at` + `session_version` bump) when the user owns incidents.
- **Benefit:** Private reports stay private, public analytics expose trends without sensitive counts, and historical incident records and evidence stay intact for review.

### 5. Unsafe File Uploads, Path Traversal, and Missing Security Headers

- **Problem:** Early `report-incident.js` dropped the actual file binary and only stored the filename string. The first backend checked uploads by extension only, served evidence inline with no `nosniff` or sandbox CSP, checked static file paths with `str.startswith()`, returned HTTP `200` on unknown `/api` paths, and sent zero HTTP security headers or CSRF checks.
- **Damage:** Evidence uploads were either fake or allowed malicious files to render on the same origin; a sibling directory sharing the `frontend` prefix could bypass path containment; cross-site requests had no server-side origin check; and malformed JSON bodies triggered unhandled `500` errors.
- **Why it existed:** Minimal first-pass handlers omitted response hardening, binary inspection, and strict input typing.
- **Solution:** Verify uploads by real file signature, isolate serving headers, use `Path.is_relative_to()`, add strict CSP/CSRF/security headers, and validate request JSON shapes.
- **How it was remediated:** Switched `report-incident.js` to `FormData`, added magic-byte verification (PNG, JPG, GIF, WEBP, PDF up to 5 MB) with UUID filenames, forced `X-Content-Type-Options: nosniff` + sandbox CSP (`as_attachment=True` for PDFs), replaced `startswith()` with `is_relative_to()`, returned proper `404` JSON on `/api*` and `404.html` on missing pages, added `Sec-Fetch-Site`/`Origin` CSRF checks and full CSP (`script-src 'self'; style-src 'self'`), added `clean_str()`/`get_json_dict()` validation, escaped SQL `LIKE` wildcards, and added in-memory rate limits on login, registration, and contact.
- **Benefit:** Only real images and PDFs are stored, uploaded files cannot execute scripts in the app origin, invalid input returns clean `400` responses instead of crashes, and standard browser protections block clickjacking, framing, and inline script injection.

### 6. Workflow State, Validation, and Frontend Runtime Bugs

- **Problem:** `PATCH /api/incidents/<id>` allowed invalid transitions (such as `Closed` back to `New` or `Assigned` without an owner). On the frontend, `login.css` was `0` bytes, `safeRedirect('login.html')` caused a redirect loop, `register.html` bypassed `minlength`, `admin.html` exposed new-user passwords as `type="text"` with unlabeled inputs, `utils.js` shifted ISO dates backward in negative-UTC timezones, `dashboard.js`/`reports.js`/`track-analyze.js` swallowed fetch errors silently, `App.showAlert` had a timer race, `contact.js` wiped pre-filled fields on reset, and `alert()`/`confirm()` blocked the UI.
- **Damage:** Broken login styling, silent blank pages when requests failed, exposed passwords on screen, corrupted incident lifecycle records, and confusing navigation loops.
- **Why it existed:** Missing shared helpers and no automated integration tests during initial development.
- **Solution:** Add one server-side transition table, fix validation and DOM helpers, replace native browser popups with native `<dialog>` elements, and cover negative cases with `pytest`.
- **How it was remediated:** Added `ALLOWED_TRANSITIONS` and active-assignee checks in `incidents.py`, merged duplicate auth/form CSS into `auth.css` and `base.css`, fixed `safeRedirect` to block `login.html`/`register.html`, enforced password length and ISO date validation, added `for`/`id` labels and `type="password"` with visibility toggles, fixed UTC date parsing and alert timer cleanup, wired proper error states, replaced `alert()`/`confirm()` with in-page dialogs, and moved inline `<script>` blocks into `JS/login.js` and `JS/register.js`.
- **Benefit:** Consistent forms and error messages across all 16 pages, reliable date display in every timezone, valid incident state history, and zero inline scripts or event handlers.

### 7. Visual Quality, Accessibility, Performance, and Motion

- **Problem:** Early pages shipped `3.45 MB` of unoptimized PNGs, 44 raw emojis as icons, hero gradients with `1.37:1` text contrast, zero `:focus-visible` outlines, zero `prefers-reduced-motion` support, sequential header/footer/auth fetches, and later an overly flat layout with unequal header buttons, an unwanted Need Help button, a header scroll loader bar, stray divider lines, and repetitive bottom-up animations.
- **Damage:** Slow page loads, unreadable hero and badge text, poor keyboard usability, noisy visual chrome, and flat static sections.
- **Why it existed:** Assets were dropped in straight from design exports, UI was assembled page by page without shared contrast tokens, and initial animations applied one uniform vertical fade everywhere.
- **Solution:** Rebuild around a single contrast-checked visual system, optimize media and icon delivery, remove clutter, and add balanced directional motion that honors reduced-motion settings.
- **How it was remediated:** Replaced `3.45 MB` of PNGs with optimized `favicon-32.png`, `logo-96.png`, `slide1.jpg`, `slide2.jpg`, and a unified `icons.svg` sprite (`~167 KB` total after trimming unused symbols); verified all text pairings at WCAG 2.1 AA (`4.62:1` to `19.29:1`); added `defer` on scripts and parallelized `layout.js` partial + auth fetches via `Promise.all`; removed `#openHelp`, `#helpDialog`, the header scroll loader/fade animation, hero/footer divider lines, and footer clutter text; equalized **Sign in**, **Report**, and **Logout** controls to `42px` height (`108px` min-width for auth CTAs); and added `@view-transition` cross-document fades plus directional `irmsSlideLeft`, `irmsSlideRight`, and rise reveals gated behind `html.js-motion` and `prefers-reduced-motion`.
- **Benefit:** Faster initial load, readable contrast on every surface, cleaner navigation across desktop/tablet/mobile (`1440px`, `1200px`, `810px`, `390px`), smooth transitions, and hover states that remain snappy with zero stuck hidden elements.

### 8. Dead Code, Dead Files, and Repository Hygiene

- **Problem:** Stray macOS `.DS_Store` files sat in three directories, `docs/demo-accounts.docs` used a non-standard extension and omitted the fourth demo account, duplicate CSS files (`login.css`, `register.css`, `contact.css`, `report-incident.css`) lingered, `mock-data.js` was loaded on pages that never read it, `First_Report.md` stayed at the root after becoming outdated, `backend/routes/users.py` had an unused `request` import, `frontend/assets/icons.svg` carried 10 unreferenced icon symbols, and unused CSS classes (`.wrap-std`, `.btn-ghost`, `.card-title`, `.mt-3`, `.row-between`, `.nav-link-btn`, `.modal-grid`, `.modal-col`, `.modal-card`) remained after the header cleanup.
- **Damage:** Confused developers reading stale docs or dead styles, inflated file sizes, and risked committing local database or macOS junk files to Git.
- **Why it existed:** Iterative refactors left old helpers, styles, and snapshot docs behind after features changed.
- **Solution:** Delete superseded files and dead symbols, normalize docs, add `.gitignore`, and add a root `LICENSE`.
- **How it was remediated:** Removed `.DS_Store` files, deleted duplicate stylesheets, renamed `mock-data.js` to `constants.js`, updated `docs/demo-accounts.md` and `docs/api-contract.md`, deleted `First_Report.md`, removed the unused `request` import in `users.py`, stripped 10 unused SVG symbols (`i-menu`, `i-chevron-left`, `i-chevron-right`, `i-inbox`, `i-refresh`, `i-check-circle`, `i-file-text`, `i-target`, `i-help`, `i-trash`) while keeping dynamically used `i-eye-off`, removed the dead CSS selectors across `base.css`, `header.css`, and `responsive.css`, kept only `README.md` and `overhaulReport.md` as root markdown docs, and added an MIT `LICENSE` copyrighted under Lovely Professional University, Punjab, India.
- **Benefit:** Clean repository ready to push to GitHub, smaller SVG and CSS payloads, accurate documentation, and zero misleading legacy files.

---

## Verification Snapshot

| Metric | Initial (`First_Report.md`) | After Full Overhaul |
|---|---|---|
| Backend Python implementation | `0` bytes (all empty) | Working Flask REST API (5 blueprints + helpers) |
| Database schema and seed | `0` bytes (all empty) | Normalized SQLite in WAL mode, foreign keys, soft-disable |
| Automated tests (`pytest`) | `0` | `9 / 9` passing (auth, RBAC, redirects, CSRF, uploads, rate limits) |
| Protected-page redirect behavior | Client-only flash after 4 fetches | Immediate server-side `302` with `Cache-Control: no-store` |
| Static image/icon payload | `3.45 MB` (3 PNGs) | `167.2 KB` (optimized JPG/PNG + pruned SVG sprite) |
| Inline `style=` / `on*=` / `alert()` / emojis | Inline scripts, inline `onerror=`, 44 emojis | `0` across all of `frontend/` |
| Root markdown docs | `First_Report.md` (stale) + minimal `README.md` | `README.md` + `overhaulReport.md` only, plus `LICENSE` |

## Known Tradeoffs and Next Steps

- Rate limiting lives in single-process memory (`backend/routes/auth_helpers.py`). Multi-worker production deployments should move it to Redis or the reverse proxy.
- SQLite is well suited for campus demos and small teams, not multi-instance high-write production. See the scaling section in [README.md](README.md) for PostgreSQL and object storage guidance.
- Cross-document `@view-transition` runs smoothly in Chromium and Safari 18.2+; Firefox currently falls back to standard instant page navigation.
