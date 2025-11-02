import sqlite3
import os

# Get the absolute path to the database
db_path = os.path.join(os.path.dirname(__file__), 'hostel.db')

# Connect to the database
conn = sqlite3.connect(db_path)
c = conn.cursor()

try:
    # Add posted_by column with default value 'warden'
    c.execute("ALTER TABLE notices ADD COLUMN posted_by TEXT DEFAULT 'warden'")
    conn.commit()
    print("Successfully added posted_by column to notices table")
except sqlite3.OperationalError as e:
    if "duplicate column" in str(e).lower():
        print("Column posted_by already exists in notices table")
    else:
        print(f"Error: {e}")

conn.close()