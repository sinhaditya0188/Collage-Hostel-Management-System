from functools import wraps
from flask import redirect, url_for, session, flash

def student_required(f):
    """Decorator to ensure a student user is logged in."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not ('user' in session and session.get('student_id')):
            flash('Please log in as a student to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def is_student():
    """Helper function to check if current user is a student"""
    return 'user' in session and session.get('student_id') is not None