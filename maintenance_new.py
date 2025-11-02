from flask import Blueprint, request, redirect, url_for, render_template, flash, session
from datetime import datetime
from utils import admin_required, student_required, query_all, execute

maintenance_bp = Blueprint('maintenance', __name__)

@maintenance_bp.route('/maintenance')
@admin_required
def maintenance():
    category = request.args.get('category')
    query = 'SELECT c.*, s.name as student_name FROM complaints c LEFT JOIN students s ON c.student_name = s.name WHERE c.category IS NOT NULL'
    args = []
    if category:
        query += ' AND c.category = ?'
        args = [category]
    query += ' ORDER BY c.status, c.created_at DESC'
    data = query_all(query, args)
    return render_template('maintenance.html', complaints=data)

@maintenance_bp.route('/maintenance/submit', methods=['POST'])
@admin_required
def maintenance_submit():
    category = request.form.get('category')
    room_no = request.form.get('room_no')
    priority = request.form.get('priority', 'Normal')
    issue = request.form.get('issue')
    created = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    execute('INSERT INTO complaints (category, room_no, priority, issue, status, created_at) VALUES (?,?,?,?,?,?)',
            (category, room_no, priority, issue, 'Pending', created))
    flash('Maintenance request submitted.', 'success')
    return redirect(url_for('maintenance.maintenance'))

@maintenance_bp.route('/maintenance/update/<int:id>', methods=['POST'])
@admin_required
def update_maintenance(id):
    status = request.form.get('status')
    notes = request.form.get('notes', '')
    updated = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if notes:
        execute('UPDATE complaints SET status=?, resolution_notes=? WHERE id=?',
                (status, notes, id))
    else:
        execute('UPDATE complaints SET status=? WHERE id=?',
                (status, id))
    flash('Maintenance request updated.', 'success')
    return redirect(url_for('maintenance.maintenance'))

@maintenance_bp.route('/maintenance/assign/<int:id>', methods=['POST'])
@admin_required
def assign_maintenance(id):
    assigned_to = request.form.get('assigned_to')
    estimated = request.form.get('estimated_completion')
    execute('UPDATE complaints SET assigned_to=?, estimated_completion=?, status=? WHERE id=?',
            (assigned_to, estimated, 'In Progress', id))
    flash('Maintenance request assigned.', 'success')
    return redirect(url_for('maintenance.maintenance'))

@maintenance_bp.route('/student/maintenance')
def student_maintenance():
    if not student_required():
        return redirect(url_for('login'))
    sid = session.get('student_id')
    student = query_all('SELECT * FROM students WHERE id = ?', (sid,))[0]
    data = query_all('SELECT * FROM complaints WHERE student_name=? AND category IS NOT NULL ORDER BY created_at DESC',
                    (student['name'],))
    return render_template('student_maintenance.html', complaints=data, student=student)

@maintenance_bp.route('/student/maintenance/submit', methods=['POST'])
def student_maintenance_submit():
    if not student_required():
        return redirect(url_for('login'))
    sid = session.get('student_id')
    student = query_all('SELECT name, room_no FROM students WHERE id = ?', (sid,))[0]
    
    category = request.form.get('category')
    room_no = student['room_no']
    priority = request.form.get('priority', 'Normal')
    issue = request.form.get('issue')
    created = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    execute('INSERT INTO complaints (student_name, category, room_no, priority, issue, status, created_at) VALUES (?,?,?,?,?,?,?)',
            (student['name'], category, room_no, priority, issue, 'Pending', created))
    flash('Maintenance request submitted.', 'success')
    return redirect(url_for('maintenance.student_maintenance'))

def setup_maintenance_routes(app):
    app.register_blueprint(maintenance_bp)