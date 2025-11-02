from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
import os
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
# Use environment variable for secret in production; fallback for development
app.secret_key = os.environ.get('HOSTEL_SECRET_KEY', 'secret123')  # change in production

# Database file (absolute path) - single source of truth
DB_PATH = os.path.join(app.root_path, 'hostel.db')


# Import utility functions
from utils import get_db_connection, query_all, execute, admin_required, student_required, set_db_path

# Import feature routes
from maintenance_new import setup_maintenance_routes
from allocation_routes import setup_allocation_routes
from access_management import setup_access_routes

# Set database path for utilities
set_db_path(DB_PATH)

# Context processor to add pending visitor count to all templates
@app.context_processor
def utility_processor():
    def get_pending_visitor_count():
        if not session.get('admin'):
            return 0
        return query_all("SELECT COUNT(*) as count FROM visitor_passes WHERE status = 'Pending'")[0]['count']
    return {'pending_visitor_count': get_pending_visitor_count()}

# Set up routes
setup_maintenance_routes(app)
setup_allocation_routes(app)
setup_access_routes(app)

def init_db():
    conn = get_db_connection()
    c = conn.cursor()
    # Admin table
    c.execute('''CREATE TABLE IF NOT EXISTS admin (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE,
                    password TEXT
                )''')

    # Student table
    c.execute('''CREATE TABLE IF NOT EXISTS students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT,
                    roll_no TEXT UNIQUE,
                    course TEXT,
                    room_no TEXT,
                    contact TEXT,
                    fee_status TEXT DEFAULT 'Unpaid'
                )''')

    # Users table for authentication (links optionally to a student)
    c.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE,
                    password TEXT,
                    role TEXT,
                    student_id INTEGER,
                    FOREIGN KEY(student_id) REFERENCES students(id)
                )''')

    # Rooms table
    c.execute('''CREATE TABLE IF NOT EXISTS rooms (
                    room_no TEXT PRIMARY KEY,
                    capacity INTEGER,
                    occupied INTEGER DEFAULT 0
                )''')
    # Ensure room_type column exists (AC / Non-AC). If DB pre-exists, try to add column safely.
    try:
        c.execute("ALTER TABLE rooms ADD COLUMN room_type TEXT DEFAULT 'Non-AC'")
    except Exception:
        # Column probably already exists or SQLite limitations; ignore
        pass

    # Complaints table
    c.execute('''CREATE TABLE IF NOT EXISTS complaints (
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
                
    # Maintenance Categories table
    c.execute('''CREATE TABLE IF NOT EXISTS maintenance_categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE,
                    description TEXT
                )''')

    # Insert default maintenance categories if they don't exist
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
    for cat_name, cat_desc in categories:
        c.execute("INSERT OR IGNORE INTO maintenance_categories (name, description) VALUES (?, ?)",
                (cat_name, cat_desc))

    # Notices table
    c.execute('''CREATE TABLE IF NOT EXISTS notices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT,
                    description TEXT,
                    created_at TEXT,
                    posted_by TEXT DEFAULT 'warden'
                )''')

    # Mess & Attendance table
    c.execute('''CREATE TABLE IF NOT EXISTS mess_attendance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_name TEXT,
                    date TEXT,
                    present INTEGER
                )''')

    # Mess menu table (meal_type: Breakfast/Lunch/Dinner, category: dry fruits, fruits, vegetables, non-veg, snacks)
    c.execute('''CREATE TABLE IF NOT EXISTS mess_menu (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    meal_type TEXT,
                    category TEXT,
                    item_name TEXT,
                    is_veg INTEGER DEFAULT 1
                )''')

    # Mess schedule: map menu items to days of week and meal types
    c.execute('''CREATE TABLE IF NOT EXISTS mess_schedule (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    menu_item_id INTEGER,
                    day_of_week TEXT,
                    meal_type TEXT,
                    UNIQUE(menu_item_id, day_of_week, meal_type),
                    FOREIGN KEY(menu_item_id) REFERENCES mess_menu(id)
                )''')

    # Seed a few default menu items if table empty
    seed = [
        # Breakfast Items
        ('Breakfast', 'Healthy Snacks', 'Poha', 1),
        ('Breakfast', 'Healthy Snacks', 'Idli Sambar', 1),
        ('Breakfast', 'Healthy Snacks', 'Boiled Eggs', 0),
        ('Breakfast', 'Fruits', 'Banana', 1),
        ('Breakfast', 'Fruits', 'Apple', 1),
        ('Breakfast', 'Fruits', 'Watermelon', 1),
        ('Breakfast', 'Dry Fruits', 'Almonds', 1),
        ('Breakfast', 'Dry Fruits', 'Raisins', 1),
        ('Breakfast', 'Dry Fruits', 'Walnuts', 1),
        
        # Lunch Items
        ('Lunch', 'Main Course', 'Dal Fry', 1),
        ('Lunch', 'Main Course', 'Egg Curry', 0),
        ('Lunch', 'Rice Items', 'Steamed Rice', 1),
        ('Lunch', 'Rice Items', 'Jeera Rice', 1),
        ('Lunch', 'Chapati', 'Roti', 1),
        ('Lunch', 'Chapati', 'Butter Naan', 1),
        ('Lunch', 'Vegetables', 'Mixed Veg Curry', 1),
        ('Lunch', 'Vegetables', 'Aloo Gobi', 1),
        ('Lunch', 'Vegetables', 'Palak Paneer', 1),
        ('Lunch', 'Non-Veg', 'Chicken Curry', 0),
        ('Lunch', 'Non-Veg', 'Fish Fry', 0),
        
        # Dinner Items
        ('Dinner', 'Main Course', 'Dal Makhani', 1),
        ('Dinner', 'Main Course', 'Paneer Butter Masala', 1),
        ('Dinner', 'Rice Items', 'Steamed Rice', 1),
        ('Dinner', 'Rice Items', 'Veg Biryani', 1),
        ('Dinner', 'Chapati', 'Roti', 1),
        ('Dinner', 'Chapati', 'Paratha', 1),
        ('Dinner', 'Vegetables', 'Mix Veg', 1),
        ('Dinner', 'Vegetables', 'Bhindi Masala', 1),
        ('Dinner', 'Non-Veg', 'Butter Chicken', 0),
        ('Dinner', 'Non-Veg', 'Egg Masala', 0)
    ]
    for meal, cat, item, isv in seed:
        c.execute("INSERT OR IGNORE INTO mess_menu (meal_type, category, item_name, is_veg) VALUES (?,?,?,?)",
                  (meal, cat, item, isv))

    # Seed a basic weekly schedule if empty (idempotent)
    try:
        existing = c.execute("SELECT COUNT(*) FROM mess_schedule").fetchone()[0]
    except Exception:
        existing = 0
    if not existing:
        days = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
        meal_types = ['Breakfast','Lunch','Dinner']
        for d in days:
            for mt in meal_types:
                # pick up to 4 items for each meal type per day
                rows = c.execute("SELECT id FROM mess_menu WHERE meal_type = ? ORDER BY id LIMIT 4", (mt,)).fetchall()
                for r in rows:
                    mid = r[0]
                    try:
                        c.execute("INSERT OR IGNORE INTO mess_schedule (menu_item_id, day_of_week, meal_type) VALUES (?,?,?)", (mid, d, mt))
                    except Exception:
                        pass

    # Student requests (leave, room change)
    c.execute('''CREATE TABLE IF NOT EXISTS requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id INTEGER,
                    type TEXT,
                    details TEXT,
                    desired_room TEXT,
                    status TEXT DEFAULT 'Pending',
                    created_at TEXT,
                    FOREIGN KEY(student_id) REFERENCES students(id)
                )''')

    # Default admin
    c.execute("INSERT OR IGNORE INTO admin (id, username, password) VALUES (1, 'warden', 'admin123')")

    conn.commit()
    conn.close()


# ---------------- Database Operations ----------------
# Note: query_all and execute functions are now imported from utils.py


# Routes are set up earlier in the file


# ---------------- Login ----------------
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        uname = request.form['username']
        pwd = request.form['password']
        conn = get_db_connection()
        c = conn.cursor()
        # First try admin (admin passwords are stored plaintext in this simple app)
        c.execute("SELECT * FROM admin WHERE username=? AND password=?", (uname, pwd))
        admin = c.fetchone()
        if admin:
            conn.close()
            session['admin'] = uname
            flash("Welcome, " + uname + "!", "success")
            return redirect(url_for('dashboard'))

        # Try users table (registered users)
        c.execute("SELECT id, username, password, role, student_id FROM users WHERE username = ?", (uname,))
        user = c.fetchone()
        conn.close()
        if user:
            stored = user[2]
            if check_password_hash(stored, pwd):
                # set session for regular user
                session['user'] = user[1]
                session['role'] = user[3]
                if user[4]:
                    session['student_id'] = user[4]
                flash(f"Welcome, {user[1]}!", "success")
                return redirect(url_for('portal'))
            else:
                flash("Invalid Credentials!", "danger")
                return redirect(url_for('login'))

        flash("Invalid Credentials!", "danger")
        return redirect(url_for('login'))
    # For GET, pass available rooms so registration modal can show availability
    rooms = query_all("SELECT room_no, capacity, occupied FROM rooms ORDER BY room_no")
    return render_template('login.html', rooms=rooms)


@app.route('/logout')
def logout():
    session.pop('admin', None)
    flash("Logged out successfully!", "info")
    return redirect('/')


# ---------------- Registration (public) ----------------
@app.route('/register', methods=['POST'])
def register():
    # Public registration for different person types (students/guests)
    name = request.form.get('name')
    role = request.form.get('role') or 'Student'
    contact = request.form.get('contact') or ''
    # For student role collect UID and course; otherwise leave UID None
    roll = request.form.get('uid') or None
    course = request.form.get('course') or ''
    room = request.form.get('room') or None
    username = request.form.get('username')
    password = request.form.get('password')

    # Basic validation
    if not name or not username or not password:
        flash('Name, username and password are required for registration.', 'danger')
        return redirect(url_for('login'))

    # If role is Student, require UID (unique)
    if role == 'Student' and not roll:
        flash('UID is required for student registration.', 'danger')
        return redirect(url_for('login'))

    # If a room was chosen, ensure it exists and has space
    if room:
        r = query_all("SELECT capacity, occupied FROM rooms WHERE room_no = ?", (room,))
        if not r:
            flash('Selected room does not exist.', 'danger')
            return redirect(url_for('login'))
        cap, occ = r[0][0], r[0][1]
        if occ >= cap:
            flash('Selected room is full. Please choose another or leave blank.', 'warning')
            return redirect(url_for('login'))

    # Use a transaction to create student and user atomically
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO students (name, roll_no, course, room_no, contact, fee_status) VALUES (?,?,?,?,?,?)",
                    (name, roll, course, room, contact, 'Unpaid'))
        student_id = cur.lastrowid

        # create user record with hashed password
        hashed = generate_password_hash(password)
        cur.execute("INSERT INTO users (username, password, role, student_id) VALUES (?,?,?,?)",
                    (username, hashed, role, student_id))

        # If room assigned, increment occupancy
        if room:
            cur.execute("UPDATE rooms SET occupied = occupied + 1 WHERE room_no = ?", (room,))

        conn.commit()
        flash('Registration successful! You can login with your username and password.', 'success')
    except sqlite3.IntegrityError as e:
        conn.rollback()
        # Could be duplicate roll or duplicate username
        msg = str(e)
        if 'username' in msg.lower():
            flash('Registration failed — username already exists.', 'danger')
        else:
            flash('Registration failed — possible duplicate UID or username.', 'danger')
    finally:
        conn.close()

    return redirect(url_for('login'))


# ---------------- Dashboard ----------------
@app.route('/dashboard')
@admin_required
def dashboard():
    # stats
    students = query_all("SELECT COUNT(*) as cnt FROM students")[0][0]
    rooms = query_all("SELECT COUNT(*) as cnt FROM rooms")[0][0]
    complaints = query_all("SELECT COUNT(*) as cnt FROM complaints WHERE status='Pending'")[0][0]
    return render_template('dashboard.html', students=students, rooms=rooms, pending_complaints=complaints)


# ---------------- Student CRUD ----------------
@app.route('/students')
@admin_required
def students():
    # include linked username if present
    data = query_all("SELECT s.*, u.username as username FROM students s LEFT JOIN users u ON u.student_id = s.id")
    rooms = query_all("SELECT room_no, capacity, occupied FROM rooms")
    return render_template('students.html', students=data, rooms=rooms)


@app.route('/admin/requests')
@admin_required
def admin_requests():
    reqs = query_all('''SELECT r.*, s.name as student_name, s.roll_no as uid
                        FROM requests r JOIN students s ON s.id = r.student_id
                        ORDER BY r.created_at DESC''')
    return render_template('admin_requests.html', requests=reqs)


@app.route('/admin/request/approve/<int:rid>', methods=['POST'])
@admin_required
def approve_request(rid):
    r = query_all('SELECT * FROM requests WHERE id = ?', (rid,))
    if not r:
        flash('Request not found.', 'danger')
        return redirect(url_for('admin_requests'))
    req = r[0]
    # handle room change
    if req['type'] == 'Room Change' and req['desired_room']:
        desired = req['desired_room']
        # check capacity
        room = query_all('SELECT capacity, occupied FROM rooms WHERE room_no = ?', (desired,))
        if not room:
            flash('Desired room does not exist.', 'danger')
            return redirect(url_for('admin_requests'))
        cap, occ = room[0][0], room[0][1]
        if occ >= cap:
            flash('Desired room is full; cannot approve room change.', 'warning')
            return redirect(url_for('admin_requests'))
        # perform room update
        sid = req['student_id']
        old = query_all('SELECT room_no FROM students WHERE id = ?', (sid,))
        old_room = old[0][0] if old else None
        execute('UPDATE students SET room_no = ? WHERE id = ?', (desired, sid))
        execute('UPDATE rooms SET occupied = occupied + 1 WHERE room_no = ?', (desired,))
        if old_room:
            execute('UPDATE rooms SET occupied = occupied - 1 WHERE room_no = ? AND occupied > 0', (old_room,))

    # mark request approved
    execute('UPDATE requests SET status = ? WHERE id = ?', ('Approved', rid))
    flash('Request approved.', 'success')
    return redirect(url_for('admin_requests'))


@app.route('/admin/request/reject/<int:rid>', methods=['POST'])
@admin_required
def reject_request(rid):
    execute('UPDATE requests SET status = ? WHERE id = ?', ('Rejected', rid))
    flash('Request rejected.', 'info')
    return redirect(url_for('admin_requests'))


@app.route('/add_student', methods=['POST'])
@admin_required
def add_student():
    name = request.form['name']
    # 'uid' field from forms maps to DB column 'roll_no'
    roll = request.form['uid']
    course = request.form['course']
    room = request.form.get('room') or None
    contact = request.form['contact']
    fee = request.form.get('fee') or "Unpaid"
    try:
        # If a room was selected, ensure it exists and has capacity before inserting
        if room:
            r = query_all("SELECT capacity, occupied FROM rooms WHERE room_no = ?", (room,))
            if not r:
                flash("Selected room does not exist.", "danger")
                return redirect('/students')
            cap, occ = r[0][0], r[0][1]
            if occ >= cap:
                flash("Selected room is already full. Choose another room.", "warning")
                return redirect('/students')
        execute("INSERT INTO students (name, roll_no, course, room_no, contact, fee_status) VALUES (?,?,?,?,?,?)",
                (name, roll, course, room, contact, fee))
        # If a room was selected, increment occupied
        if room:
            execute("UPDATE rooms SET occupied = occupied + 1 WHERE room_no = ?", (room,))
        flash("Student added successfully!", "success")
    except sqlite3.IntegrityError:
        flash("UID must be unique. Student not added.", "danger")
    return redirect('/students')


@app.route('/delete_student/<int:id>')
@admin_required
def delete_student(id):
    # decrement room occupied if assigned
    student = query_all("SELECT room_no FROM students WHERE id=?", (id,))
    if student and student[0][0]:
        # only decrement if occupied > 0 to avoid negative counts
        execute("UPDATE rooms SET occupied = occupied - 1 WHERE room_no = ? AND occupied > 0", (student[0][0],))
    execute("DELETE FROM students WHERE id=?", (id,))
    flash("Student deleted!", "warning")
    return redirect('/students')


@app.route('/update_student/<int:id>', methods=['POST'])
@admin_required
def update_student(id):
    name = request.form['name']
    # 'uid' field from forms maps to DB column 'roll_no'
    roll = request.form['uid']
    course = request.form['course']
    room = request.form.get('room') or None
    contact = request.form['contact']
    fee = request.form.get('fee') or "Unpaid"

    # get old room to adjust occupancy
    old = query_all("SELECT room_no FROM students WHERE id=?", (id,))
    old_room = old[0][0] if old else None
    # If changing to a different room, verify capacity before updating
    try:
        if room and room != old_room:
            r = query_all("SELECT capacity, occupied FROM rooms WHERE room_no = ?", (room,))
            if not r:
                flash("Selected room does not exist.", "danger")
                return redirect('/students')
            cap, occ = r[0][0], r[0][1]
            if occ >= cap:
                flash("Selected room is full. Choose another.", "warning")
                return redirect('/students')

        # update student
        execute('''UPDATE students 
                 SET name=?, roll_no=?, course=?, room_no=?, contact=?, fee_status=? 
                 WHERE id=?''', (name, roll, course, room, contact, fee, id))
        # adjust room occupancies safely
        if old_room != room:
            if old_room:
                execute("UPDATE rooms SET occupied = occupied - 1 WHERE room_no = ? AND occupied > 0", (old_room,))
            if room:
                execute("UPDATE rooms SET occupied = occupied + 1 WHERE room_no = ?", (room,))
        flash("Student updated!", "info")
    except sqlite3.IntegrityError:
        flash("UID must be unique. Update failed.", "danger")
    return redirect('/students')


# ---------------- Room Management ----------------
@app.route('/rooms')
@admin_required
def rooms():
    data = query_all("SELECT room_no, capacity, occupied, room_type FROM rooms ORDER BY room_no")
    return render_template('rooms.html', rooms=data)


@app.route('/add_room', methods=['POST'])
@admin_required
def add_room():
    room_no = request.form['room_no']
    capacity = int(request.form['capacity'])
    room_type = request.form.get('room_type', 'Non-AC')  # Default to Non-AC if not specified
    try:
        execute("INSERT INTO rooms (room_no, capacity, occupied, room_type) VALUES (?, ?, 0, ?)", 
                (room_no, capacity, room_type))
        flash("Room added successfully!", "success")
    except sqlite3.IntegrityError:
        flash("Room number already exists.", "danger")
    return redirect('/rooms')


# Room allotment endpoint (manual allot)
@app.route('/allot_room', methods=['POST'])
@admin_required
def allot_room():
    student_id = int(request.form['student_id'])
    room_no = request.form['room_no']
    # check availability
    room = query_all("SELECT capacity, occupied FROM rooms WHERE room_no = ?", (room_no,))
    if not room:
        flash("Room does not exist.", "danger")
        return redirect('/students')
    capacity, occupied = room[0][0], room[0][1]
    if occupied >= capacity:
        flash("Room is full. Choose another.", "warning")
        return redirect('/students')
    # get student's old room and update
    old = query_all("SELECT room_no FROM students WHERE id = ?", (student_id,))
    old_room = old[0][0] if old else None
    # if student already in the same room, no-op
    if old_room == room_no:
        flash("Student is already allotted to this room.", "info")
        return redirect('/students')
    execute("UPDATE students SET room_no=? WHERE id=?", (room_no, student_id))
    execute("UPDATE rooms SET occupied = occupied + 1 WHERE room_no = ?", (room_no,))
    if old_room:
        execute("UPDATE rooms SET occupied = occupied - 1 WHERE room_no = ? AND occupied > 0", (old_room,))
    flash("Room allotted successfully!", "success")
    return redirect('/students')


# ---------------- Complaints ----------------
@app.route('/complaints', methods=['GET', 'POST'])
@admin_required
def complaints():
    if request.method == 'POST':
        name = request.form['student'] or "Anonymous"
        issue = request.form['issue']
        created = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        execute("INSERT INTO complaints (student_name, issue, status, created_at) VALUES (?, ?, ?, ?)",
                (name, issue, 'Pending', created))
        flash("Complaint registered!", "info")
    data = query_all("SELECT * FROM complaints ORDER BY status, created_at DESC")
    return render_template('complaints.html', complaints=data)


@app.route('/resolve_complaint/<int:id>')
@admin_required
def resolve_complaint(id):
    execute("UPDATE complaints SET status='Resolved' WHERE id=?", (id,))
    flash("Complaint resolved!", "success")
    return redirect('/complaints')


@app.route('/delete_complaint/<int:id>')
@admin_required
def delete_complaint(id):
    execute("DELETE FROM complaints WHERE id=?", (id,))
    flash("Complaint deleted.", "warning")
    return redirect('/complaints')


# ---------------- Notices ----------------
@app.route('/notices', methods=['GET', 'POST'])
@admin_required
def notices():
    if request.method == 'POST':
        title = request.form['title']
        desc = request.form['desc']
        created = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        posted_by = 'warden'  # Since this is admin-only route, always warden
        execute("INSERT INTO notices (title, description, created_at, posted_by) VALUES (?, ?, ?, ?)", 
                (title, desc, created, posted_by))
        flash("Notice uploaded!", "success")
    data = query_all("SELECT * FROM notices ORDER BY created_at DESC")
    return render_template('notices.html', notices=data)


@app.route('/delete_notice/<int:id>')
@admin_required
def delete_notice(id):
    # Only warden can delete their own notices
    notice = query_all("SELECT * FROM notices WHERE id=?", (id,))
    if not notice or notice[0]['posted_by'] != 'warden':
        flash("Cannot delete this notice.", "danger")
        return redirect('/notices')
    execute("DELETE FROM notices WHERE id=?", (id,))
    flash("Notice deleted.", "warning")
    return redirect('/notices')


# ---------------- Mess & Attendance ----------------
@app.route('/mess', methods=['GET', 'POST'])
@admin_required
def mess():
    if request.method == 'POST':
        name = request.form['student']
        date = request.form['date'] or datetime.now().strftime("%Y-%m-%d")
        present = 1 if request.form.get('present') == 'on' else 0
        execute("INSERT INTO mess_attendance (student_name, date, present) VALUES (?, ?, ?)", (name, date, present))
        flash("Attendance marked!", "info")
    data = query_all("SELECT * FROM mess_attendance ORDER BY date DESC")
    students = query_all("SELECT name FROM students ORDER BY name")
    menu = query_all("SELECT * FROM mess_menu ORDER BY meal_type, category")
    return render_template('mess.html', mess=data, students=students, menu=menu)


@app.route('/mess/schedule', methods=['GET', 'POST'])
@admin_required
def mess_schedule():
    # Admin UI to edit weekly schedule
    days = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
    meal_types = ['Breakfast','Lunch','Dinner']
    # Load all menu items grouped by meal type
    menu_items = {}
    for mt in meal_types:
        menu_items[mt] = query_all('SELECT id, item_name, category, is_veg FROM mess_menu WHERE meal_type = ? ORDER BY category, item_name', (mt,))

    if request.method == 'POST':
        # Expect form fields like schedule-Monday-Breakfast -> list of ids
        # Clear existing schedule and insert new selections
        # For simplicity, we'll remove entries for provided days/meals and re-insert
        for d in days:
            for mt in meal_types:
                key = f'schedule-{d}-{mt}'
                # remove existing
                execute('DELETE FROM mess_schedule WHERE day_of_week = ? AND meal_type = ?', (d, mt))
                ids = request.form.getlist(key)
                for mid in ids:
                    try:
                        execute('INSERT OR IGNORE INTO mess_schedule (menu_item_id, day_of_week, meal_type) VALUES (?,?,?)', (int(mid), d, mt))
                    except Exception:
                        pass

        # Ensure Wed/Fri/Sun Lunch contains at least one non-veg item
        for d in ['Wednesday', 'Friday', 'Sunday']:
            rows = query_all('''SELECT m.is_veg FROM mess_schedule s JOIN mess_menu m ON s.menu_item_id = m.id
                                WHERE s.day_of_week = ? AND s.meal_type = 'Lunch' ''', (d,))
            has_nonveg = any(r['is_veg'] == 0 for r in rows)
            if not has_nonveg:
                # try to pick first non-veg lunch item
                fallback = query_all("SELECT id FROM mess_menu WHERE meal_type = 'Lunch' AND is_veg = 0 LIMIT 1")
                if fallback:
                    execute('INSERT OR IGNORE INTO mess_schedule (menu_item_id, day_of_week, meal_type) VALUES (?,?,?)', (fallback[0]['id'], d, 'Lunch'))
                    flash(f'Auto-added a non-veg item for {d} Lunch to satisfy policy.', 'info')

        flash('Schedule updated successfully.', 'success')
        return redirect(url_for('mess_schedule'))

    # GET: load existing schedule to pre-select
    existing = query_all('SELECT s.day_of_week, s.meal_type, s.menu_item_id FROM mess_schedule s')
    selected = {}
    for e in existing:
        key = f"{e['day_of_week']}||{e['meal_type']}"
        selected.setdefault(key, []).append(e['menu_item_id'])

    return render_template('mess_schedule.html', days=days, meal_types=meal_types, menu_items=menu_items, selected=selected)

@app.route('/add_menu_item', methods=['POST'])
@admin_required
def add_menu_item():
    item_name = request.form['item_name']
    meal_type = request.form['meal_type']
    category = request.form['category']
    is_veg = 1 if request.form.get('is_veg') == 'on' else 0
    
    execute("""INSERT INTO mess_menu (meal_type, category, item_name, is_veg) 
               VALUES (?, ?, ?, ?)""", (meal_type, category, item_name, is_veg))
    flash("Menu item added successfully!", "success")
    return redirect(url_for('mess'))

@app.route('/delete_menu_item/<int:id>')
@admin_required
def delete_menu_item(id):
    execute("DELETE FROM mess_menu WHERE id=?", (id,))
    flash("Menu item deleted.", "info")
    return redirect(url_for('mess'))


# ---------------- Fees ----------------
@app.route('/fees', methods=['GET', 'POST'])
@admin_required
def fees():
    if request.method == 'POST':
        student_id = int(request.form['student_id'])
        status = request.form['fee_status']
        execute("UPDATE students SET fee_status = ? WHERE id = ?", (status, student_id))
        flash("Fee status updated.", "success")
    students = query_all("SELECT id, name, roll_no, fee_status FROM students ORDER BY name")
    return render_template('fees.html', students=students)


# ---------------- User Portal ----------------
@app.route('/portal')
def portal():
    # simple portal for registered users
    if 'user' not in session:
        return redirect(url_for('login'))
    user = session.get('user')
    role = session.get('role')
    student_info = None
    if session.get('student_id'):
        sid = session.get('student_id')
        student_info = query_all('SELECT * FROM students WHERE id = ?', (sid,))
        student_info = student_info[0] if student_info else None
    return render_template('portal.html', user=user, role=role, student=student_info)


# ---------------- Student module (student-facing routes) ----------------
@app.route('/student/rooms')
def student_rooms():
    if not student_required():
        return redirect(url_for('login'))
    rooms = query_all("SELECT room_no, capacity, occupied, room_type FROM rooms ORDER BY room_no")
    return render_template('student_rooms.html', rooms=rooms)


@app.route('/student/mess')
def student_mess():
    # Student must be logged in
    if not student_required():
        return redirect(url_for('login'))

    # Build weekly menu: days -> meal_type -> list of items
    days_order = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
    weekly = {d: {'Breakfast': [], 'Lunch': [], 'Dinner': []} for d in days_order}

    rows = query_all('''
        SELECT s.day_of_week, s.meal_type, m.item_name, m.category, m.is_veg
        FROM mess_schedule s JOIN mess_menu m ON s.menu_item_id = m.id
        ORDER BY CASE s.day_of_week
            WHEN 'Monday' THEN 1 WHEN 'Tuesday' THEN 2 WHEN 'Wednesday' THEN 3 WHEN 'Thursday' THEN 4
            WHEN 'Friday' THEN 5 WHEN 'Saturday' THEN 6 WHEN 'Sunday' THEN 7 ELSE 8 END, s.meal_type
    ''')

    for r in rows:
        day = r['day_of_week']
        mt = r['meal_type']
        item = {'name': r['item_name'], 'category': r['category'], 'is_veg': r['is_veg']}
        if day in weekly and mt in weekly[day]:
            weekly[day][mt].append(item)

    return render_template('student_mess.html', weekly=weekly, days=days_order)


@app.route('/student/fees')
def student_fees():
    if not student_required():
        return redirect(url_for('login'))
    sid = session.get('student_id')
    student = query_all('SELECT * FROM students WHERE id = ?', (sid,))
    student = student[0] if student else None
    return render_template('student_fees.html', student=student)


@app.route('/student/notices')
def student_notices():
    if not student_required():
        return redirect(url_for('login'))
    notices = query_all('SELECT * FROM notices ORDER BY created_at DESC')
    return render_template('student_notices.html', notices=notices)


@app.route('/student/complaints', methods=['GET', 'POST'])
def student_complaints():
    if not student_required():
        return redirect(url_for('login'))
    sid = session.get('student_id')
    student = query_all('SELECT name FROM students WHERE id = ?', (sid,))
    name = student[0][0] if student else session.get('user')
    if request.method == 'POST':
        issue = request.form.get('issue')
        created = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        execute('INSERT INTO complaints (student_name, issue, status, created_at) VALUES (?,?,?,?)',
                (name, issue, 'Pending', created))
        flash('Complaint submitted.', 'success')
        return redirect(url_for('student_complaints'))
    data = query_all('SELECT * FROM complaints WHERE student_name = ? ORDER BY created_at DESC', (name,))
    return render_template('complaints.html', complaints=data)


@app.route('/student/requests', methods=['GET', 'POST'])
def student_requests():
    if not student_required():
        return redirect(url_for('login'))
    sid = session.get('student_id')
    if request.method == 'POST':
        typ = request.form.get('type')
        details = request.form.get('details')
        desired_room = request.form.get('desired_room') or None
        created = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        execute('INSERT INTO requests (student_id, type, details, desired_room, status, created_at) VALUES (?,?,?,?,?,?)',
                (sid, typ, details, desired_room, 'Pending', created))
        flash('Request submitted.', 'success')
        return redirect(url_for('student_requests'))
    reqs = query_all('SELECT * FROM requests WHERE student_id = ? ORDER BY created_at DESC', (sid,))
    return render_template('student_requests.html', requests=reqs)


@app.route('/student/profile', methods=['GET', 'POST'])
def student_profile():
    if not student_required():
        return redirect(url_for('login'))
    sid = session.get('student_id')
    if request.method == 'POST':
        name = request.form.get('name')
        course = request.form.get('course')
        contact = request.form.get('contact')
        execute('UPDATE students SET name=?, course=?, contact=? WHERE id=?', (name, course, contact, sid))
        flash('Profile updated.', 'success')
        return redirect(url_for('student_profile'))
    student = query_all('SELECT * FROM students WHERE id = ?', (sid,))
    student = student[0] if student else None
    return render_template('student_profile.html', student=student)


# ---------------- Run App ----------------
if __name__ == '__main__':
    # Ensure database and tables exist on every start. init_db() uses CREATE TABLE IF NOT EXISTS
    # so calling it unconditionally is safe and idempotent.
    init_db()
    app.run(debug=True)
