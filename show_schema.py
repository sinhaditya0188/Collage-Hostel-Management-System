import sqlite3

def get_table_schema(table_name):
    conn = sqlite3.connect('hostel.db')
    cur = conn.cursor()
    cur.execute(f"SELECT sql FROM sqlite_master WHERE type='table' AND name='{table_name}';")
    result = cur.fetchone()
    conn.close()
    print(result[0] if result else f"Table {table_name} not found.")

get_table_schema('complaints')