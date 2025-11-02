from flask import Blueprint, request, jsonify, render_template, flash, redirect, url_for
from utils import admin_required
from smart_allocation import SmartAllocation, apply_allocation

allocation_bp = Blueprint('allocation', __name__)
allocator = SmartAllocation()

def setup_allocation_routes(app):
    @allocation_bp.route('/admin/allocation')
    @admin_required
    def allocation_dashboard():
        return render_template('allocation_dashboard.html')

    @allocation_bp.route('/admin/allocation/suggest/<int:student_id>')
    @admin_required
    def suggest_room(student_id):
        """Get room suggestion for a single student"""
        suggested_room = allocator.suggest_room(student_id)
        if suggested_room:
            return jsonify({
                'success': True,
                'room': suggested_room
            })
        return jsonify({
            'success': False,
            'message': 'No suitable rooms available'
        })

    @allocation_bp.route('/admin/allocation/batch', methods=['POST'])
    @admin_required
    def batch_allocate():
        """Perform batch allocation"""
        unassigned_only = request.form.get('unassigned_only', 'true').lower() == 'true'
        suggestions = allocator.batch_allocate(unassigned_only)
        return jsonify({
            'success': True,
            'allocations': suggestions
        })

    @allocation_bp.route('/admin/allocation/apply', methods=['POST'])
    @admin_required
    def apply_suggested():
        """Apply a suggested allocation"""
        student_id = request.form.get('student_id', type=int)
        room_no = request.form.get('room_no')
        
        if not student_id or not room_no:
            flash('Missing required parameters', 'danger')
            return redirect(url_for('allocation.allocation_dashboard'))
            
        success = apply_allocation(student_id, room_no)
        
        if success:
            flash(f'Successfully allocated room {room_no}', 'success')
        else:
            flash('Failed to apply allocation', 'danger')
            
        return redirect(url_for('allocation.allocation_dashboard'))
        
    # Register the blueprint with the app
    app.register_blueprint(allocation_bp)