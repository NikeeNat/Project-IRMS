# IRMS Requirements Specification

## 1. Purpose
The Incident Report Management System (IRMS) provides a centralized web platform to report, triage, assign, investigate, and resolve incidents across an institution.

## 2. User Roles & Permissions
| Role | Capabilities |
|---|---|
| **Public (Anonymous)** | View landing and informational pages (`index.html`, `about.html`, `guidelines.html`, `privacy.html`), view anonymized analytics (`track-analyze.html`), submit contact messages (`contact.html`), register (`register.html`), and log in (`login.html`). |
| **Reporter** | Submit new incident reports with optional evidence (PNG, JPG, GIF, WEBP, PDF up to 5 MB), view and search **their own** submitted incidents, inspect incident timeline history, view personal summary reports, and update their profile/password. |
| **Officer** | View all submitted incidents across the organization, filter/search incidents, update incident statuses (`New`, `Under Review`, `Assigned`, `In Progress`, `Resolved`, `Closed`), assign incidents to officers/admins, add investigation/timeline notes, view evidence attachments, and view global summary reports. |
| **Admin** | All Officer capabilities, plus managing user accounts (create Reporter/Officer/Admin users, delete non-self users), deleting incidents, and reviewing submitted Contact Us messages. |

## 3. Functional Requirements
1. **Authentication & Session Management**: Passwords hashed with `pbkdf2:sha256`; HTTP-only session cookies; role-guarded routes on both backend API and frontend views.
2. **Incident Lifecycle**: Reports enter as `New`, transition through `Under Review`, `Assigned`, `In Progress`, `Resolved`, and `Closed`, with every status, assignment, or note change appended to `incident_timeline`.
3. **Evidence Attachments**: Optional upload of image/PDF evidence up to 5 MB, stored safely on the server and served only to authorized users.
4. **Reporting & Analytics**: Role-scoped summary metrics for authenticated users and anonymized aggregate statistics for the public Track & Analyze page.
5. **Contact Support**: Public contact form stored in SQLite and viewable in the Admin Panel.

## 4. Non-Functional Requirements
- Persistent SQLite database initialized automatically from `database/schema.sql` and `database/seed.sql`.
- Server-side input validation and XSS-safe frontend rendering.
- Clean responsive layout across desktop and mobile viewports.
