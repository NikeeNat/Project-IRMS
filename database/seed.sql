PRAGMA foreign_keys = ON;

INSERT INTO users (id, name, email, password_hash, role, dept, created_at) VALUES
(1, 'Admin User', 'admin@irms.test', 'pbkdf2:sha256:1000000$hdkxvMuDdI9h8okk$549fbcb792f4503afbde2319f8d58e77c2166a49d31aa21aaf2848b6dbbaf5ca', 'admin', 'Administration', '2026-09-01T08:00:00Z'),
(2, 'Officer Sipho', 'officer@irms.test', 'pbkdf2:sha256:1000000$gh6iXz9iLL9JDbXY$9468140e68ec3e9994b8731060ee74272813309e55aea058c48958b6d8342a49', 'officer', 'Safety', '2026-09-01T08:05:00Z'),
(3, 'Nicole Moyo', 'user@irms.test', 'pbkdf2:sha256:1000000$EQMUievHtjF22YOK$127c77ea86a0a8c60760d576a53cb6d2b5b012709a576c52d56944ce6dffac74', 'reporter', 'Computer Applications', '2026-09-01T08:10:00Z'),
(4, 'Nyan Tiawon', 'nyan@irms.test', 'pbkdf2:sha256:1000000$Ws0OSwCwI4Fz3QzP$c435cbe0a4dc3d07d53d042737dc6553eb4f0d84873a797404964332ae9e0374', 'reporter', 'Computer Applications', '2026-09-01T08:15:00Z');

INSERT INTO incidents (
    id, title, category, description, location, incident_date,
    people_involved, priority, status, reporter_id, assigned_to,
    evidence_filename, evidence_stored_name, created_at, updated_at
) VALUES
(1001, 'Slippery floor near Block C entrance', 'Safety Hazard', 'Water leakage caused a wet floor near the main entrance. Several students nearly slipped.', 'Block C — Main Entrance', '2026-09-10', 'Facilities staff', 'High', 'Under Review', 3, NULL, '', '', '2026-09-10T09:15:00Z', '2026-09-11T10:20:00Z'),
(1002, 'Broken lab chair in Computer Lab 2', 'Property Damage', 'Chair seat cracked. Unsafe to sit on.', 'Computer Lab 2', '2026-09-12', '', 'Medium', 'Assigned', 4, 2, '', '', '2026-09-12T11:05:00Z', '2026-09-12T15:30:00Z'),
(1003, 'Unauthorized access to server room', 'Security Issue', 'An unknown person was seen entering the server room without a badge.', 'IT Block — Server Room', '2026-09-13', 'Unidentified male, ~30s', 'Critical', 'In Progress', 3, 2, '', '', '2026-09-13T08:40:00Z', '2026-09-13T12:10:00Z'),
(1004, 'Projector not working in Lecture Hall 1', 'Equipment Failure', 'Projector powers on but shows no signal.', 'Lecture Hall 1', '2026-09-14', '', 'Low', 'Resolved', 4, 2, '', '', '2026-09-14T07:55:00Z', '2026-09-15T16:00:00Z'),
(1005, 'Verbal altercation in cafeteria', 'Misconduct', 'Two students were involved in a heated argument.', 'Cafeteria', '2026-09-15', 'Two students', 'Medium', 'Closed', 3, 1, '', '', '2026-09-15T13:20:00Z', '2026-09-16T10:00:00Z');

INSERT INTO incident_timeline (incident_id, actor_id, text, created_at) VALUES
(1001, 3, 'Report submitted by Nicole Moyo', '2026-09-10T09:15:00Z'),
(1001, 1, 'Status set to Under Review by Admin User', '2026-09-10T14:00:00Z'),
(1002, 4, 'Report submitted by Nyan Tiawon', '2026-09-12T11:05:00Z'),
(1002, 1, 'Assigned to Officer Sipho', '2026-09-12T15:30:00Z'),
(1003, 3, 'Report submitted by Nicole Moyo', '2026-09-13T08:40:00Z'),
(1003, 1, 'Marked Critical by Admin User', '2026-09-13T09:00:00Z'),
(1003, 2, 'Investigation started by Officer Sipho', '2026-09-13T12:10:00Z'),
(1004, 4, 'Report submitted by Nyan Tiawon', '2026-09-14T07:55:00Z'),
(1004, 2, 'Marked Resolved by Officer Sipho', '2026-09-15T16:00:00Z'),
(1005, 3, 'Report submitted by Nicole Moyo', '2026-09-15T13:20:00Z'),
(1005, 1, 'Closed by Admin User', '2026-09-16T10:00:00Z');
