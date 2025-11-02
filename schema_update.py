import sqlite3

def apply_schema_updates():
    conn = sqlite3.connect('hostel.db')
    cur = conn.cursor()
    
    print("Backing up existing complaints data...")
    cur.execute("SELECT * FROM complaints")
    old_complaints = cur.fetchall()
    
    print("Updating complaints table schema...")
    # Drop and recreate complaints table
    cur.execute("DROP TABLE IF EXISTS complaints")
    cur.execute('''CREATE TABLE complaints (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_name TEXT,
        category TEXT,
        room_no TEXT,
        priority TEXT DEFAULT 'Normal',
        issue TEXT,
        status TEXT DEFAULT 'Pending',
        assigned_to TEXT,
        estimated_completion TEXT,
        resolution_notes TEXT,
        created_at TEXT,
        FOREIGN KEY(room_no) REFERENCES rooms(room_no)
    )''')
    
    print("Creating maintenance_categories table...")
    cur.execute("DROP TABLE IF EXISTS maintenance_categories")
    cur.execute('''CREATE TABLE maintenance_categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE,
        description TEXT
    )''')
    
    print("Inserting default maintenance categories...")
    categories = [
        ('Plumbing', 'Water leaks, taps, drainage issues'),
        ('Electrical', 'Light fixtures, power outlets, wiring problems'),
        ('HVAC', 'Air conditioning, heating, ventilation'),
        ('Carpentry', 'Furniture repairs, door/window issues'),
        ('Appliances', 'Common area appliances, kitchen equipment'),
        ('Cleaning', 'Deep cleaning requests, pest control'),
        ('Internet/Network', 'Wi-Fi issues, network connectivity'),
        ('Security', 'Lock issues, security equipment'),
        ('Others', 'Other maintenance requests')
    ]
    cur.executemany("INSERT INTO maintenance_categories (name, description) VALUES (?, ?)", categories)
    
    print("Restoring old complaints data...")
    for c in old_complaints:
        # Map old data to new schema - old order: id, student_name, issue, status, created_at
        cur.execute('''INSERT INTO complaints 
                    (id, student_name, issue, status, created_at, category)
                    VALUES (?, ?, ?, ?, ?, ?)''',
                    (c[0], c[1], c[2], c[3], c[4], 'Others'))
    
    conn.commit()
    print("Schema update complete!")
    conn.close()

apply_schema_updates()