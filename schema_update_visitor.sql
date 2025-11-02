-- Visitor Management
CREATE TABLE IF NOT EXISTS visitor_passes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    visitor_name TEXT NOT NULL,
    student_id INTEGER,
    room_no TEXT,
    purpose TEXT NOT NULL,
    check_in_time DATETIME,
    check_out_time DATETIME,
    status TEXT DEFAULT 'Active',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(student_id) REFERENCES students(id),
    FOREIGN KEY(room_no) REFERENCES rooms(room_no)
);

-- Digital Access Records
CREATE TABLE IF NOT EXISTS access_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER,
    room_no TEXT,
    access_type TEXT CHECK(access_type IN ('Entry', 'Exit')),
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    status TEXT DEFAULT 'Approved',
    device_location TEXT,
    FOREIGN KEY(student_id) REFERENCES students(id),
    FOREIGN KEY(room_no) REFERENCES rooms(room_no)
);

-- Access Cards/Keys
CREATE TABLE IF NOT EXISTS access_cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    card_number TEXT UNIQUE NOT NULL,
    student_id INTEGER UNIQUE,
    issue_date DATETIME DEFAULT CURRENT_TIMESTAMP,
    expiry_date DATETIME,
    status TEXT DEFAULT 'Active',
    FOREIGN KEY(student_id) REFERENCES students(id)
);

-- Blacklisted Visitors
CREATE TABLE IF NOT EXISTS blacklisted_visitors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    visitor_name TEXT NOT NULL,
    reason TEXT NOT NULL,
    blacklisted_date DATETIME DEFAULT CURRENT_TIMESTAMP,
    blacklisted_by INTEGER,
    FOREIGN KEY(blacklisted_by) REFERENCES admin(id)
);