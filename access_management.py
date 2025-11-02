from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from datetime import datetime, timedelta
from utils import admin_required, query_all, execute
from auth_utils import student_required
import random
import string

access_bp = Blueprint('access', __name__)

def generate_card_number():
    """Generate a unique 8-character alphanumeric card number"""
    while True:
        card_number = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
        existing = query_all("SELECT id FROM access_cards WHERE card_number = ?", (card_number,))
        if not existing:
            return card_number

@access_bp.route('/access/dashboard')
@admin_required
def access_dashboard():
    # Get recent access logs
    recent_logs = query_all("""
        SELECT l.*, s.name as student_name 
        FROM access_logs l 
        JOIN students s ON l.student_id = s.id 
        ORDER BY l.timestamp DESC LIMIT 50
    """)
    
    # Get active visitor passes
    active_visitors = query_all("""
        SELECT v.*, s.name as student_name 
        FROM visitor_passes v 
        JOIN students s ON v.student_id = s.id 
        WHERE v.status = 'Active'
        ORDER BY v.check_in_time DESC
    """)
    
    return render_template('access_dashboard.html', 
                         recent_logs=recent_logs, 
                         active_visitors=active_visitors)

@access_bp.route('/access/cards')
@admin_required
def manage_cards():
    cards = query_all("""
        SELECT c.*, s.name as student_name, s.roll_no
        FROM access_cards c
        JOIN students s ON c.student_id = s.id
        ORDER BY c.status, c.issue_date DESC
    """)
    students = query_all("SELECT id, name, roll_no FROM students WHERE id NOT IN (SELECT student_id FROM access_cards WHERE status = 'Active')")
    return render_template('access_cards.html', cards=cards, students=students)

@access_bp.route('/access/card/issue', methods=['POST'])
@admin_required
def issue_card():
    student_id = request.form.get('student_id')
    if not student_id:
        flash('Student ID is required', 'danger')
        return redirect(url_for('access.manage_cards'))
    
    card_number = generate_card_number()
    expiry_date = (datetime.now() + timedelta(days=365)).strftime('%Y-%m-%d %H:%M:%S')
    
    execute("""
        INSERT INTO access_cards (card_number, student_id, expiry_date)
        VALUES (?, ?, ?)
    """, (card_number, student_id, expiry_date))
    
    flash(f'Access card issued successfully', 'success')
    return redirect(url_for('access.manage_cards'))

@access_bp.route('/access/card/<int:id>/deactivate', methods=['POST'])
@admin_required
def deactivate_card(id):
    execute("UPDATE access_cards SET status = 'Inactive' WHERE id = ?", (id,))
    flash('Access card deactivated', 'success')
    return redirect(url_for('access.manage_cards'))

@access_bp.route('/visitors')
@admin_required
def visitor_management():
    # Get pending requests first (prioritize these)
    pending_passes = query_all("""
        SELECT v.*, s.name as student_name, s.room_no as student_room
        FROM visitor_passes v
        JOIN students s ON v.student_id = s.id
        WHERE v.status = 'Pending'
        ORDER BY v.check_in_time ASC  -- Show oldest requests first
    """)
    
    active_passes = query_all("""
        SELECT v.*, s.name as student_name
        FROM visitor_passes v
        JOIN students s ON v.student_id = s.id
        WHERE v.status = 'Active'
        ORDER BY v.check_in_time DESC
    """)
    
    past_visits = query_all("""
        SELECT v.*, s.name as student_name
        FROM visitor_passes v
        JOIN students s ON v.student_id = s.id
        WHERE v.status = 'Completed'
        ORDER BY v.check_in_time DESC
        LIMIT 50
    """)
    
    blacklist = query_all("SELECT * FROM blacklisted_visitors ORDER BY blacklisted_date DESC")

    # Provide students list for check-in form
    students = query_all("SELECT id, name, room_no FROM students ORDER BY name")

    # Pre-process completed visits to compute durations
    processed_past = []
    for v in past_visits:
        vdict = dict(v)
        try:
            check_in = vdict.get('check_in_time')
            check_out = vdict.get('check_out_time')
            if check_in and check_out:
                # Convert string timestamps to datetime objects
                check_in_dt = datetime.strptime(check_in, '%Y-%m-%d %H:%M:%S')
                check_out_dt = datetime.strptime(check_out, '%Y-%m-%d %H:%M:%S')
                # Calculate duration in minutes
                duration = int((check_out_dt - check_in_dt).total_seconds() // 60)
                vdict['duration_mins'] = duration
                # Format timestamps for display
                vdict['check_in_formatted'] = check_in_dt.strftime('%Y-%m-%d %I:%M %p')
                vdict['check_out_formatted'] = check_out_dt.strftime('%Y-%m-%d %I:%M %p')
            else:
                vdict['duration_mins'] = None
                vdict['check_in_formatted'] = check_in
                vdict['check_out_formatted'] = check_out
        except (ValueError, TypeError):
            vdict['duration_mins'] = None
            vdict['check_in_formatted'] = check_in
            vdict['check_out_formatted'] = check_out
        processed_past.append(vdict)

    return render_template('visitors.html', 
                         active_passes=active_passes,
                         pending_passes=pending_passes,
                         past_visits=processed_past,
                         blacklist=blacklist,
                         students=students)


@access_bp.route('/visitor/<int:id>/approve', methods=['POST'])
@admin_required
def approve_visitor_request(id):
    # Mark pending request active and set check_in_time
    execute("""
        UPDATE visitor_passes
        SET status = 'Active', check_in_time = ?
        WHERE id = ? AND status = 'Pending'
    """, (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), id))
    flash('Visitor request approved and checked in.', 'success')
    return redirect(url_for('access.visitor_management'))


@access_bp.route('/visitor/<int:id>/reject', methods=['POST'])
@admin_required
def reject_visitor_request(id):
    execute("""
        UPDATE visitor_passes
        SET status = 'Rejected'
        WHERE id = ? AND status = 'Pending'
    """, (id,))
    flash('Visitor request rejected.', 'info')
    return redirect(url_for('access.visitor_management'))

@access_bp.route('/visitor/check-in', methods=['POST'])
@admin_required
def visitor_checkin():
    visitor_name = request.form.get('visitor_name')
    student_id = request.form.get('student_id')
    purpose = request.form.get('purpose')
    room_no = query_all("SELECT room_no FROM students WHERE id = ?", (student_id,))[0]['room_no']
    
    # Check if visitor is blacklisted
    blacklisted = query_all("SELECT id FROM blacklisted_visitors WHERE visitor_name = ?", (visitor_name,))
    if blacklisted:
        flash('This visitor is blacklisted and cannot be granted access', 'danger')
        return redirect(url_for('access.visitor_management'))
    
    execute("""
        INSERT INTO visitor_passes 
        (visitor_name, student_id, room_no, purpose, check_in_time, status)
        VALUES (?, ?, ?, ?, ?, 'Active')
    """, (visitor_name, student_id, room_no, purpose, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    
    flash('Visitor checked in successfully', 'success')
    return redirect(url_for('access.visitor_management'))

@access_bp.route('/visitor/<int:id>/check-out', methods=['POST'])
@admin_required
def visitor_checkout(id):
    execute("""
        UPDATE visitor_passes 
        SET status = 'Completed', check_out_time = ?
        WHERE id = ?
    """, (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), id))
    
    flash('Visitor checked out successfully', 'success')
    return redirect(url_for('access.visitor_management'))

@access_bp.route('/visitor/blacklist', methods=['POST'])
@admin_required
def blacklist_visitor():
    visitor_name = request.form.get('visitor_name')
    reason = request.form.get('reason')
    
    execute("""
        INSERT INTO blacklisted_visitors (visitor_name, reason, blacklisted_by)
        VALUES (?, ?, ?)
    """, (visitor_name, reason, session.get('admin_id', 1)))
    
    flash('Visitor has been blacklisted', 'warning')
    return redirect(url_for('access.visitor_management'))

@access_bp.route('/student/access')
@student_required
def student_access():
    student_id = session.get('student_id')
    
    # Get student's access card info
    card = query_all("SELECT * FROM access_cards WHERE student_id = ?", (student_id,))
    
    # Get recent access history
    access_history = query_all("""
        SELECT * FROM access_logs 
        WHERE student_id = ? 
        ORDER BY timestamp DESC LIMIT 20
    """, (student_id,))
    
    # Get recent visitor passes
    visitor_passes = query_all("""
        SELECT * FROM visitor_passes 
        WHERE student_id = ? 
        ORDER BY check_in_time DESC LIMIT 10
    """, (student_id,))
    
    return render_template('student_access.html',
                         card=card[0] if card else None,
                         access_history=access_history,
                         visitor_passes=visitor_passes)

@access_bp.route('/student/visitor-request', methods=['POST'])
@student_required
def request_visitor_pass():
    student_id = session.get('student_id')
    visitor_name = request.form.get('visitor_name')
    purpose = request.form.get('purpose')
    
    # Check if visitor is blacklisted
    blacklisted = query_all("SELECT id FROM blacklisted_visitors WHERE visitor_name = ?", (visitor_name,))
    if blacklisted:
        flash('This visitor cannot be granted access', 'danger')
        return redirect(url_for('access.student_access'))
    
    room_no = query_all("SELECT room_no FROM students WHERE id = ?", (student_id,))[0]['room_no']
    
    execute("""
        INSERT INTO visitor_passes 
        (visitor_name, student_id, room_no, purpose, check_in_time, status)
        VALUES (?, ?, ?, ?, ?, 'Pending')
    """, (visitor_name, student_id, room_no, purpose, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    
    flash('Visitor pass requested successfully', 'success')
    return redirect(url_for('access.student_access'))

def setup_access_routes(app):
    app.register_blueprint(access_bp)
    
    # Create tables if they don't exist
    with open('schema_update_visitor.sql', 'r') as f:
        sql_script = f.read()
        for statement in sql_script.split(';'):
            if statement.strip():
                execute(statement)