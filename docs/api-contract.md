# IRMS REST API Contract

Base URL: `/api` (served alongside static frontend on `http://127.0.0.1:5000`).  
Authentication uses HTTP-only SameSite cookies (`irms_session` in dev; `__Host-irms_session` with `Secure` in production) plus server-side `session_version` revocation. Unsafe `/api/*` methods enforce Fetch Metadata (`Sec-Fetch-Site`) and `Origin` checks. Error responses return `{ "error": "<message>" }`.

## Auth (`/api/auth`)
- `POST /api/auth/login` (rate-limited 10/60s) — Body: `{ email, password }` -> `200 { user }` | `400/401/429`
- `POST /api/auth/register` (rate-limited 10/60s) — Body: `{ name, email, dept, password }` (6..128 chars, creates `reporter`) -> `201 { user }` | `400/409/429`
- `POST /api/auth/logout` — Revokes `session_version`, clears session, & sends `Clear-Site-Data` -> `200 { ok: true }`
- `GET /api/auth/session` — Public session probe (avoids `401` console noise) -> `200 { authenticated, user }`
- `GET /api/auth/me` — Auth required -> `200 { user }` | `401`
- `PUT /api/auth/profile` — Auth required; Body: `{ name, dept?, currentPassword?, newPassword? }` (password change bumps `session_version`, revoking other sessions) -> `200 { user }` | `400`

## Incidents (`/api/incidents`)
- `GET /api/incidents` — Auth required; query params `q`, `status`, `category`, `priority`, `limit` (1..200, default 50), `offset`. Reporters see only their own; officers/admins see all -> `200 { incidents, total, limit, offset }`
- `GET /api/incidents/<id>` — Auth required (owner or officer/admin) -> `200 { incident }` | `403/404`
- `POST /api/incidents` — Auth required; `multipart/form-data` or JSON (`title`, `category`, `priority`, `incidentDate` YYYY-MM-DD, `location`, `description`, `peopleInvolved?`, `evidenceFile?` magic-byte verified PNG/JPG/GIF/WEBP/PDF <= 4 MB, stored in database) -> `201 { incident }` | `400/413`
- `PATCH /api/incidents/<id>` — Officer/Admin only; Body: `{ status?, priority?, assignedTo?, note? }` (enforces `ALLOWED_TRANSITIONS` and requires active owner for `Assigned`) -> `200 { incident }` | `400/403/404`
- `DELETE /api/incidents/<id>` — Admin only (also removes evidence file safely) -> `200 { ok: true }` | `403/404`
- `GET /api/incidents/<id>/evidence` — Auth required (owner or officer/admin); `nosniff` + sandbox CSP; PDFs served as `attachment` -> File stream | `403/404`

## Users (`/api/users`)
- `GET /api/users` — Admin only -> `200 { users }`
- `GET /api/users/officers` — Officer/Admin only (active staff only) -> `200 { users }`
- `POST /api/users` — Admin only; Body: `{ name, email, dept?, role, password }` -> `201 { user }` | `400/409`
- `DELETE /api/users/<id>` — Admin only (cannot remove self). Soft-disables (`disabled_at` + bumps `session_version`) if user owns incidents; hard-deletes otherwise -> `200 { ok: true, action: "disabled"|"deleted", user? }` | `400/403/404`

## Reports & Contact (`/api`)
- `GET /api/reports/summary` — Auth required (scoped for reporters, global for officers/admins) -> `200 { total, open, resolved, critical, byStatus, byPriority, byCategory }`
- `GET /api/reports/public-summary` — Public anonymized aggregates (omits `critical` and `byPriority`) -> `200 { total, open, resolved, byStatus, byCategory }`
- `POST /api/contact` (rate-limited 5/60s) — Public; Body: `{ fullName, email, phone?, address?, subject, message }` -> `201 { message }` | `400/429`
- `GET /api/contact` — Admin only; query params `limit`, `offset` -> `200 { messages, total, limit, offset }`
