import re
from datetime import date, datetime, timezone

CATEGORIES = [
    "Accident / Injury",
    "Safety Hazard",
    "Security Issue",
    "Property Damage",
    "Misconduct",
    "Equipment Failure",
    "Technical Problem",
    "Other",
]

STATUSES = [
    "New",
    "Under Review",
    "Assigned",
    "In Progress",
    "Resolved",
    "Closed",
]

PRIORITIES = ["Low", "Medium", "High", "Critical"]

ROLES = ["reporter", "officer", "admin"]

# Valid lifecycle transitions for incident triage (allows stepping back to review/progress when reopened)
ALLOWED_TRANSITIONS = {
    "New": {"New", "Under Review", "Assigned"},
    "Under Review": {"Under Review", "Assigned", "In Progress", "Resolved", "Closed"},
    "Assigned": {"Assigned", "Under Review", "In Progress", "Resolved"},
    "In Progress": {"In Progress", "Assigned", "Under Review", "Resolved"},
    "Resolved": {"Resolved", "In Progress", "Closed"},
    "Closed": {"Closed", "Under Review"},
}

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def is_valid_email(email: str) -> bool:
    return bool(email and len(email) <= 254 and EMAIL_RE.match(email.strip()))


def is_valid_iso_date(value: str) -> bool:
    if not value or not ISO_DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def serialize_user(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "dept": row["dept"] or "",
        "disabled": bool(row["disabled_at"]),
        "createdAt": row["created_at"],
    }


def serialize_incident(row, timeline_rows=None) -> dict:
    evidence_name = row["evidence_filename"] or ""
    evidence_stored = row["evidence_stored_name"] or ""
    timeline = [
        {"id": t["id"], "at": t["created_at"], "text": t["text"]}
        for t in (timeline_rows or [])
    ]
    return {
        "id": row["id"],
        "title": row["title"],
        "category": row["category"],
        "description": row["description"],
        "location": row["location"],
        "incidentDate": row["incident_date"],
        "peopleInvolved": row["people_involved"] or "",
        "priority": row["priority"],
        "status": row["status"],
        "reporterId": row["reporter_id"],
        "reporterName": row["reporter_name"],
        "assignedTo": row["assigned_to"],
        "assignedName": row["assigned_name"],
        "evidence": evidence_name,
        "evidenceUrl": f"/api/incidents/{row['id']}/evidence" if evidence_stored else None,
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
        "timeline": timeline,
    }


def serialize_contact(row) -> dict:
    return {
        "id": row["id"],
        "fullName": row["full_name"],
        "email": row["email"],
        "phone": row["phone"] or "",
        "address": row["address"] or "",
        "subject": row["subject"],
        "message": row["message"],
        "createdAt": row["created_at"],
    }
