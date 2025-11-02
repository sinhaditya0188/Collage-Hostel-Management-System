import numpy as np
from datetime import datetime
from typing import List, Dict, Tuple
from utils import query_all, execute

class SmartAllocation:
    def __init__(self):
        self.weights = {
            'room_capacity': 0.3,      # Prefer optimal room capacity usage
            'course_proximity': 0.2,    # Students in same course near each other
            'year_group': 0.15,        # Balance of different year students
            'maintenance': 0.2,        # Rooms with fewer maintenance issues
            'noise_level': 0.15        # Balance quiet/social preferences
        }
    
    def get_room_score(self, room_no: str) -> float:
        """Calculate room score based on maintenance history and current status"""
        # Get maintenance history for the room
        maintenance_history = query_all("""
            SELECT COUNT(*) as issues, 
                   SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) as resolved
            FROM complaints 
            WHERE room_no = ? AND category IS NOT NULL
            AND created_at >= date('now', '-6 months')
        """, (room_no,))
        
        total_issues = maintenance_history[0]['issues'] or 0
        resolved_issues = maintenance_history[0]['resolved'] or 0
        
        if total_issues == 0:
            return 1.0  # Perfect score for rooms with no issues
        
        # Calculate score based on resolution rate and issue frequency
        resolution_rate = resolved_issues / total_issues
        issue_frequency_penalty = 1 / (1 + total_issues * 0.1)  # Decreases as issues increase
        
        return (resolution_rate * 0.7 + issue_frequency_penalty * 0.3)
    
    def get_course_proximity_score(self, room_no: str, student_course: str) -> float:
        """Calculate score based on proximity to students in same course"""
        nearby_students = query_all("""
            SELECT course, COUNT(*) as count
            FROM students 
            WHERE room_no = ? OR room_no IN (
                SELECT r2.room_no 
                FROM rooms r1, rooms r2 
                WHERE r1.room_no = ? 
                AND ABS(CAST(REPLACE(r1.room_no, 'R', '') AS INTEGER) - 
                        CAST(REPLACE(r2.room_no, 'R', '') AS INTEGER)) <= 2
            )
            GROUP BY course
        """, (room_no, room_no))
        
        if not nearby_students:
            return 1.0  # No students nearby, neutral score
        
        same_course_count = sum(r['count'] for r in nearby_students if r['course'] == student_course)
        total_nearby = sum(r['count'] for r in nearby_students)
        
        if total_nearby == 0:
            return 1.0
            
        # Aim for a mix: not too isolated, not too concentrated
        ratio = same_course_count / total_nearby
        return 1 - abs(0.5 - ratio)  # Score highest when ratio is around 50%
    
    def get_year_group_score(self, room_no: str, student_roll: str) -> float:
        """Calculate score based on year group distribution"""
        try:
            student_year = '20' + student_roll[:2]  # Assuming roll number starts with year
            
            nearby_students = query_all("""
                SELECT SUBSTR(roll_no, 1, 2) as year, COUNT(*) as count
                FROM students 
                WHERE room_no = ? OR room_no IN (
                    SELECT r2.room_no 
                    FROM rooms r1, rooms r2 
                    WHERE r1.room_no = ? 
                    AND ABS(CAST(REPLACE(r1.room_no, 'R', '') AS INTEGER) - 
                            CAST(REPLACE(r2.room_no, 'R', '') AS INTEGER)) <= 2
                )
                GROUP BY SUBSTR(roll_no, 1, 2)
            """, (room_no, room_no))
            
            if not nearby_students:
                return 1.0
                
            same_year_count = sum(r['count'] for r in nearby_students if '20'+r['year'] == student_year)
            total_nearby = sum(r['count'] for r in nearby_students)
            
            if total_nearby == 0:
                return 1.0
                
            # Aim for a good mix of year groups
            ratio = same_year_count / total_nearby
            return 1 - abs(0.4 - ratio)  # Score highest when ratio is around 40%
            
        except (ValueError, IndexError):
            return 0.5  # Default score if year extraction fails
    
    def calculate_room_scores(self, student_data: Dict) -> List[Tuple[str, float]]:
        """Calculate scores for all available rooms for a given student"""
        available_rooms = query_all("""
            SELECT r.room_no, r.capacity, r.occupied
            FROM rooms r
            WHERE r.capacity > r.occupied
        """)
        
        room_scores = []
        for room in available_rooms:
            # Base capacity score - prefer rooms that won't be too empty or full
            capacity_score = 1 - abs(0.8 - (room['occupied'] + 1) / room['capacity'])
            
            # Get other component scores
            maintenance_score = self.get_room_score(room['room_no'])
            course_score = self.get_course_proximity_score(room['room_no'], student_data['course'])
            year_score = self.get_year_group_score(room['room_no'], student_data['roll_no'])
            
            # Calculate weighted total score
            total_score = (
                self.weights['room_capacity'] * capacity_score +
                self.weights['maintenance'] * maintenance_score +
                self.weights['course_proximity'] * course_score +
                self.weights['year_group'] * year_score
            )
            
            room_scores.append((room['room_no'], total_score))
        
        # Sort rooms by score in descending order
        return sorted(room_scores, key=lambda x: x[1], reverse=True)
    
    def suggest_room(self, student_id: int) -> str:
        """Suggest the best room for a given student"""
        student = query_all("SELECT * FROM students WHERE id = ?", (student_id,))[0]
        
        # Get scored room suggestions
        room_scores = self.calculate_room_scores({
            'course': student['course'],
            'roll_no': student['roll_no']
        })
        
        if not room_scores:
            return None  # No available rooms
            
        # Return the room number with the highest score
        return room_scores[0][0]
    
    def batch_allocate(self, unassigned_only: bool = True) -> List[Dict]:
        """Perform batch allocation for multiple students"""
        # Get students needing allocation
        query = "SELECT * FROM students WHERE room_no IS NULL" if unassigned_only else "SELECT * FROM students"
        students = query_all(query)
        
        allocations = []
        for student in students:
            suggested_room = self.suggest_room(student['id'])
            if suggested_room:
                allocations.append({
                    'student_id': student['id'],
                    'name': student['name'],
                    'current_room': student['room_no'],
                    'suggested_room': suggested_room
                })
        
        return allocations

def apply_allocation(student_id: int, room_no: str) -> bool:
    """Apply a room allocation for a student"""
    try:
        # Check room availability
        room = query_all("SELECT capacity, occupied FROM rooms WHERE room_no = ?", (room_no,))[0]
        if room['occupied'] >= room['capacity']:
            return False
            
        # Get student's current room
        student = query_all("SELECT room_no FROM students WHERE id = ?", (student_id,))[0]
        old_room = student['room_no']
        
        # Update student's room
        execute("UPDATE students SET room_no = ? WHERE id = ?", (room_no, student_id))
        
        # Update room occupancy
        execute("UPDATE rooms SET occupied = occupied + 1 WHERE room_no = ?", (room_no,))
        if old_room:
            execute("UPDATE rooms SET occupied = occupied - 1 WHERE room_no = ? AND occupied > 0", (old_room,))
        
        return True
        
    except Exception as e:
        print(f"Error applying allocation: {e}")
        return False