import sqlite3
import os
from functools import wraps
from flask import redirect, url_for, session, flash

# Database path
DB_PATH = None  # Will be set by app.py


def set_db_path(path):
    global DB_PATH
    DB_PATH = path


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def query_all(query, args=()):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(query, args)
    rows = cur.fetchall()
    conn.close()
    return rows


def execute(query, args=()):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(query, args)
    conn.commit()
    conn.close()


def admin_required(f):
    """Decorator to ensure an admin is logged in. Redirects to login otherwise."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'admin' not in session:
            return redirect('/')
        return f(*args, **kwargs)

    return decorated


def student_login_required(f):
    """Decorator to ensure a student user is logged in."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not ('user' in session and session.get('student_id')):
            flash('Please log in as a student to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)

    return decorated


def student_required():
    """Predicate for templates/routes to check if a student is logged in (returns bool)."""
    return 'user' in session and session.get('student_id') is not None


def is_student():
    """Alias for student_required"""
    return student_required()