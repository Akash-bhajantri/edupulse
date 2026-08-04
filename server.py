import http.server
import socketserver
import json
import sqlite3
import os
import urllib.parse
from datetime import datetime

PORT = 5050
DB_FILE = 'edupulse_v2.db'

def get_db():
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 10000;')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('PRAGMA foreign_keys = ON;')

    # 1. Users Table (Authentication)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL,
        name TEXT NOT NULL,
        role TEXT CHECK(role IN ('admin', 'mentor', 'student')) NOT NULL,
        student_id TEXT NULL,
        email TEXT NOT NULL,
        reset_code TEXT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # 2. Students Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS students (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        usn TEXT NOT NULL UNIQUE,
        department TEXT NOT NULL,
        email TEXT NOT NULL,
        phone TEXT,
        avatar TEXT,
        gpa REAL NOT NULL,
        attendance INTEGER NOT NULL,
        mentor TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # 3. Trajectories Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS trajectories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id TEXT NOT NULL,
        sem TEXT NOT NULL,
        gpa REAL NOT NULL,
        attendance INTEGER NOT NULL,
        FOREIGN KEY (student_id) REFERENCES students (id) ON DELETE CASCADE
    )
    ''')

    # 4. Concerns / Observations Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS concerns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id TEXT NOT NULL,
        text TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (student_id) REFERENCES students (id) ON DELETE CASCADE
    )
    ''')

    # 5. Goals Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS goals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id TEXT NOT NULL,
        text TEXT NOT NULL,
        completed INTEGER DEFAULT 0,
        FOREIGN KEY (student_id) REFERENCES students (id) ON DELETE CASCADE
    )
    ''')

    # 6. Sessions Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        student_id TEXT NOT NULL,
        date TEXT NOT NULL,
        time TEXT NOT NULL,
        type TEXT NOT NULL,
        status TEXT NOT NULL,
        notes TEXT,
        mentor TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (student_id) REFERENCES students (id) ON DELETE CASCADE
    )
    ''')

    # 7. Thresholds Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS thresholds (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        high_att INTEGER DEFAULT 75,
        high_gpa REAL DEFAULT 6.0,
        med_att INTEGER DEFAULT 82,
        med_gpa REAL DEFAULT 7.0
    )
    ''')

    cursor.execute('''
    INSERT OR IGNORE INTO thresholds (id, high_att, high_gpa, med_att, med_gpa)
    VALUES (1, 75, 6.0, 82, 7.0)
    ''')

    # 8. Assignments Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS assignments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id TEXT NOT NULL,
        title TEXT NOT NULL,
        subject TEXT NOT NULL,
        due_date TEXT NOT NULL,
        status TEXT CHECK(status IN ('Pending', 'Submitted', 'Graded')) DEFAULT 'Pending',
        score REAL NULL,
        max_score REAL DEFAULT 100,
        instructions TEXT,
        feedback TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (student_id) REFERENCES students (id) ON DELETE CASCADE
    )
    ''')

    # 9. Notifications Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id TEXT NOT NULL,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        is_read INTEGER DEFAULT 0,
        sent_by TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (student_id) REFERENCES students (id) ON DELETE CASCADE
    )
    ''')

    # Seed Initial Data if count < 10
    cursor.execute('SELECT COUNT(*) as count FROM students')
    if cursor.fetchone()['count'] < 10:
        seed_mock_data(cursor)

    conn.commit()
    conn.close()

def seed_mock_data(cursor):
    # Seed Super Admin
    cursor.execute('''
    INSERT OR IGNORE INTO users (username, password, name, role, email)
    VALUES ('admin', 'admin123', 'College Academic Admin', 'admin', 'admin@university.edu')
    ''')

    # Seed Multiple Faculty Mentors
    mentors_seed = [
        {"username": "aris.vance", "name": "Dr. Aris Vance", "email": "a.vance@university.edu"},
        {"username": "elena.rostova", "name": "Prof. Elena Rostova", "email": "e.rostova@university.edu"},
        {"username": "marcus.chen", "name": "Dr. Marcus Chen", "email": "m.chen@university.edu"},
        {"username": "sarah.jenkins", "name": "Prof. Sarah Jenkins", "email": "s.jenkins@university.edu"}
    ]

    for m in mentors_seed:
        cursor.execute('''
        INSERT OR IGNORE INTO users (username, password, name, role, email)
        VALUES (?, 'mentor123', ?, 'mentor', ?)
        ''', (m['username'], m['name'], m['email']))

    # Seed Mock Students Across All Mentors & Departments
    mock_students = [
        # --- DR. ARIS VANCE (CS & EC) ---
        {
            "id": "STD-101",
            "name": "Alexander Chen",
            "usn": "1DS21CS045",
            "department": "Computer Science",
            "email": "a.chen@university.edu",
            "phone": "+1 (555) 234-8910",
            "avatar": "https://images.unsplash.com/photo-1539571696357-5a69c17a67c6?w=150&auto=format&fit=crop&q=80",
            "gpa": 5.4,
            "attendance": 68,
            "mentor": "Dr. Aris Vance",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 8.4, "attendance": 92},
                {"sem": "Sem 2", "gpa": 7.2, "attendance": 82},
                {"sem": "Sem 3", "gpa": 6.0, "attendance": 74},
                {"sem": "Sem 4", "gpa": 5.4, "attendance": 68}
            ],
            "concerns": [
                "Attendance below 75% threshold in Data Structures Lab",
                "Missed 3 consecutive mentorship check-ins",
                "GPA dropped 1.8 points over last two semesters"
            ],
            "goals": [
                {"text": "Attend weekly Data Structures peer tutoring", "completed": 0},
                {"text": "Submit makeup lab assignments by Friday", "completed": 1},
                {"text": "Bi-weekly progress check-in with Dr. Vance", "completed": 0}
            ],
            "sessions": [
                {"id": "S-901", "date": "2026-07-20", "time": "11:30 AM", "type": "Academic Remediation", "status": "Completed", "notes": "Reviewed semester 3 backlogs. Student agreed to join remedial peer study circle.", "mentor": "Dr. Aris Vance"}
            ],
            "assignments": [
                {"title": "Remedial Data Structures Assignment 1", "subject": "Data Structures", "due_date": "2026-08-10", "status": "Pending", "instructions": "Complete Binary Tree traversal problems to boost lab grade.", "max_score": 100},
                {"title": "Linear Algebra Review Quiz", "subject": "Mathematics", "due_date": "2026-07-25", "status": "Graded", "score": 85, "max_score": 100, "instructions": "Review vectors and matrix transformations.", "feedback": "Good improvement on vector spaces!"}
            ],
            "notifications": [
                {"title": "Mandatory Mentorship Meeting Scheduled", "message": "Your mentor Dr. Aris Vance has scheduled a check-in session for Thursday at 11:30 AM.", "sent_by": "Dr. Aris Vance"}
            ]
        },
        {
            "id": "STD-105",
            "name": "Rohan Kulkarni",
            "usn": "1DS22EC056",
            "department": "Electronics",
            "email": "r.kulkarni@university.edu",
            "phone": "+1 (555) 678-9012",
            "avatar": "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=150&auto=format&fit=crop&q=80",
            "gpa": 5.1,
            "attendance": 64,
            "mentor": "Dr. Aris Vance",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 6.8, "attendance": 80},
                {"sem": "Sem 2", "gpa": 6.0, "attendance": 75},
                {"sem": "Sem 3", "gpa": 5.5, "attendance": 68},
                {"sem": "Sem 4", "gpa": 5.1, "attendance": 64}
            ],
            "concerns": [
                "Critical High Risk: Attendance 64%, GPA 5.1",
                "Failing Embedded Systems & Signals"
            ],
            "goals": [
                {"text": "Submit medical certificates to Dean office", "completed": 0},
                {"text": "Attend daily remedial lab hours", "completed": 0}
            ],
            "sessions": [],
            "assignments": [],
            "notifications": []
        },
        {
            "id": "STD-107",
            "name": "Vikramaditya Rao",
            "usn": "1DS21CS088",
            "department": "Computer Science",
            "email": "v.rao@university.edu",
            "phone": "+1 (555) 111-2233",
            "avatar": "https://images.unsplash.com/photo-1506794778202-cad84cf45f1d?w=150&auto=format&fit=crop&q=80",
            "gpa": 8.2,
            "attendance": 94,
            "mentor": "Dr. Aris Vance",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 7.8, "attendance": 90},
                {"sem": "Sem 2", "gpa": 8.0, "attendance": 92},
                {"sem": "Sem 3", "gpa": 8.1, "attendance": 93},
                {"sem": "Sem 4", "gpa": 8.2, "attendance": 94}
            ],
            "concerns": [],
            "goals": [{"text": "Publish Open Source OS Kernel Module", "completed": 1}],
            "sessions": [],
            "assignments": [],
            "notifications": []
        },
        {
            "id": "STD-108",
            "name": "Niharika Patel",
            "usn": "1DS22EC014",
            "department": "Electronics",
            "email": "n.patel@university.edu",
            "phone": "+1 (555) 222-3344",
            "avatar": "https://images.unsplash.com/photo-1524504388940-b1c1722653e1?w=150&auto=format&fit=crop&q=80",
            "gpa": 7.1,
            "attendance": 85,
            "mentor": "Dr. Aris Vance",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 6.9, "attendance": 82},
                {"sem": "Sem 2", "gpa": 7.0, "attendance": 84},
                {"sem": "Sem 3", "gpa": 7.1, "attendance": 85}
            ],
            "concerns": [],
            "goals": [{"text": "VLSI Circuit Design Workshop", "completed": 0}],
            "sessions": [],
            "assignments": [],
            "notifications": []
        },

        # --- PROF. ELENA ROSTOVA (DS & CS) ---
        {
            "id": "STD-102",
            "name": "Priya Sharma",
            "usn": "1DS21DS012",
            "department": "Data Science",
            "email": "p.sharma@university.edu",
            "phone": "+1 (555) 345-6789",
            "avatar": "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80",
            "gpa": 5.9,
            "attendance": 88,
            "mentor": "Prof. Elena Rostova",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 7.8, "attendance": 90},
                {"sem": "Sem 2", "gpa": 7.0, "attendance": 89},
                {"sem": "Sem 3", "gpa": 6.2, "attendance": 88},
                {"sem": "Sem 4", "gpa": 5.9, "attendance": 88}
            ],
            "concerns": [
                "GPA below 6.0 cutoff in Machine Learning Core",
                "Scored 42% in Midterm Exam"
            ],
            "goals": [
                {"text": "Complete Python Linear Algebra refresher module", "completed": 1},
                {"text": "Weekly office hour visits with Prof. Rostova", "completed": 0}
            ],
            "sessions": [
                {"id": "S-902", "date": "2026-07-28", "time": "02:00 PM", "type": "Academic Remediation", "status": "Completed", "notes": "Identified math concept gaps in regression algorithms. Assigned TA tutor.", "mentor": "Prof. Elena Rostova"}
            ],
            "assignments": [
                {"title": "Machine Learning Regression Practice", "subject": "Machine Learning", "due_date": "2026-08-12", "status": "Pending", "instructions": "Implement Gradient Descent algorithm in Python notebook.", "max_score": 100}
            ],
            "notifications": [
                {"title": "New Remedial Assignment Added", "message": "Prof. Elena Rostova added a Machine Learning practice assignment to help boost your GPA.", "sent_by": "Prof. Elena Rostova"}
            ]
        },
        {
            "id": "STD-106",
            "name": "Emily Watson",
            "usn": "1DS21CS099",
            "department": "Computer Science",
            "email": "e.watson@university.edu",
            "phone": "+1 (555) 789-0123",
            "avatar": "https://images.unsplash.com/photo-1544005313-94ddf0286df2?w=150&auto=format&fit=crop&q=80",
            "gpa": 7.9,
            "attendance": 91,
            "mentor": "Prof. Elena Rostova",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 7.5, "attendance": 90},
                {"sem": "Sem 2", "gpa": 7.7, "attendance": 92},
                {"sem": "Sem 3", "gpa": 7.8, "attendance": 91},
                {"sem": "Sem 4", "gpa": 7.9, "attendance": 91}
            ],
            "concerns": [],
            "goals": [{"text": "Lead the Hackathon Team for TechFest", "completed": 1}],
            "sessions": [],
            "assignments": [],
            "notifications": []
        },
        {
            "id": "STD-109",
            "name": "Siddharth Nair",
            "usn": "1DS22DS043",
            "department": "Data Science",
            "email": "s.nair@university.edu",
            "phone": "+1 (555) 333-4455",
            "avatar": "https://images.unsplash.com/photo-1501196354995-cbb51c65aaea?w=150&auto=format&fit=crop&q=80",
            "gpa": 6.2,
            "attendance": 74,
            "mentor": "Prof. Elena Rostova",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 7.1, "attendance": 80},
                {"sem": "Sem 2", "gpa": 6.5, "attendance": 76},
                {"sem": "Sem 3", "gpa": 6.2, "attendance": 74}
            ],
            "concerns": ["Attendance 74% (Below threshold)"],
            "goals": [{"text": "Improve Data Mining lab attendance", "completed": 0}],
            "sessions": [],
            "assignments": [],
            "notifications": []
        },

        # --- DR. MARCUS CHEN (AI & ML) ---
        {
            "id": "STD-103",
            "name": "Marcus Brody",
            "usn": "1DS22AI089",
            "department": "AI & Machine Learning",
            "email": "m.brody@university.edu",
            "phone": "+1 (555) 456-7890",
            "avatar": "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=150&auto=format&fit=crop&q=80",
            "gpa": 8.9,
            "attendance": 95,
            "mentor": "Dr. Marcus Chen",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 8.5, "attendance": 94},
                {"sem": "Sem 2", "gpa": 8.7, "attendance": 96},
                {"sem": "Sem 3", "gpa": 8.8, "attendance": 95},
                {"sem": "Sem 4", "gpa": 8.9, "attendance": 95}
            ],
            "concerns": [],
            "goals": [
                {"text": "Submit IEEE Research Paper draft on Neural Nets", "completed": 1},
                {"text": "Prepare for Summer AI Research Internship", "completed": 1}
            ],
            "sessions": [
                {"id": "S-903", "date": "2026-06-15", "time": "09:00 AM", "type": "Career & Skill Advisory", "status": "Completed", "notes": "Reviewed internship applications for Top AI labs.", "mentor": "Dr. Marcus Chen"}
            ],
            "assignments": [],
            "notifications": []
        },
        {
            "id": "STD-110",
            "name": "Ananya Rao",
            "usn": "1DS22AI088",
            "department": "AI & Machine Learning",
            "email": "a.rao@university.edu",
            "phone": "+1 (555) 444-5566",
            "avatar": "https://images.unsplash.com/photo-1494790108377-be9c29b29330?w=150&auto=format&fit=crop&q=80",
            "gpa": 5.2,
            "attendance": 70,
            "mentor": "Dr. Marcus Chen",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 6.8, "attendance": 82},
                {"sem": "Sem 2", "gpa": 5.8, "attendance": 75},
                {"sem": "Sem 3", "gpa": 5.2, "attendance": 70}
            ],
            "concerns": ["High Risk: GPA 5.2 & Attendance 70%"],
            "goals": [{"text": "Attend Deep Learning tutorial sessions", "completed": 0}],
            "sessions": [],
            "assignments": [],
            "notifications": []
        },
        {
            "id": "STD-111",
            "name": "Rahul Deshmukh",
            "usn": "1DS21AI032",
            "department": "AI & Machine Learning",
            "email": "r.deshmukh@university.edu",
            "phone": "+1 (555) 555-6677",
            "avatar": "https://images.unsplash.com/photo-1522075469751-3a6694fb2f61?w=150&auto=format&fit=crop&q=80",
            "gpa": 6.8,
            "attendance": 80,
            "mentor": "Dr. Marcus Chen",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 6.5, "attendance": 78},
                {"sem": "Sem 2", "gpa": 6.7, "attendance": 79},
                {"sem": "Sem 3", "gpa": 6.8, "attendance": 80}
            ],
            "concerns": [],
            "goals": [{"text": "Build Computer Vision portfolio project", "completed": 1}],
            "sessions": [],
            "assignments": [],
            "notifications": []
        },

        # --- PROF. SARAH JENKINS (IT & CS) ---
        {
            "id": "STD-104",
            "name": "Sophia Martinez",
            "usn": "1DS21IT034",
            "department": "Information Technology",
            "email": "s.martinez@university.edu",
            "phone": "+1 (555) 567-8901",
            "avatar": "https://images.unsplash.com/photo-1517841905240-472988babdf9?w=150&auto=format&fit=crop&q=80",
            "gpa": 6.4,
            "attendance": 72,
            "mentor": "Prof. Sarah Jenkins",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 7.2, "attendance": 85},
                {"sem": "Sem 2", "gpa": 6.8, "attendance": 78},
                {"sem": "Sem 3", "gpa": 6.5, "attendance": 75},
                {"sem": "Sem 4", "gpa": 6.4, "attendance": 72}
            ],
            "concerns": [
                "Attendance 72% (Medium Risk Threshold Alert)",
                "Inconsistent submission of web security homeworks"
            ],
            "goals": [
                {"text": "Clear attendance backlog in Cyber Security course", "completed": 0}
            ],
            "sessions": [],
            "assignments": [],
            "notifications": []
        },
        {
            "id": "STD-112",
            "name": "Kevin Zhang",
            "usn": "1DS22IT061",
            "department": "Information Technology",
            "email": "k.zhang@university.edu",
            "phone": "+1 (555) 666-7788",
            "avatar": "https://images.unsplash.com/photo-1519085360753-af0119f7cbe7?w=150&auto=format&fit=crop&q=80",
            "gpa": 5.3,
            "attendance": 66,
            "mentor": "Prof. Sarah Jenkins",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 6.4, "attendance": 75},
                {"sem": "Sem 2", "gpa": 5.8, "attendance": 70},
                {"sem": "Sem 3", "gpa": 5.3, "attendance": 66}
            ],
            "concerns": ["High Risk: Attendance 66%, GPA 5.3"],
            "goals": [{"text": "Attend Cloud Computing lab retakes", "completed": 0}],
            "sessions": [],
            "assignments": [],
            "notifications": []
        },
        {
            "id": "STD-113",
            "name": "Ishaan Malhotra",
            "usn": "1DS21IT092",
            "department": "Information Technology",
            "email": "i.malhotra@university.edu",
            "phone": "+1 (555) 777-8899",
            "avatar": "https://images.unsplash.com/photo-1472099645785-5658abf4ff4e?w=150&auto=format&fit=crop&q=80",
            "gpa": 8.5,
            "attendance": 92,
            "mentor": "Prof. Sarah Jenkins",
            "trajectory": [
                {"sem": "Sem 1", "gpa": 8.1, "attendance": 90},
                {"sem": "Sem 2", "gpa": 8.3, "attendance": 91},
                {"sem": "Sem 3", "gpa": 8.5, "attendance": 92}
            ],
            "concerns": [],
            "goals": [{"text": "Complete AWS Solutions Architect Certification", "completed": 1}],
            "sessions": [],
            "assignments": [],
            "notifications": []
        }
    ]

    for s in mock_students:
        cursor.execute('''
        INSERT OR IGNORE INTO students (id, name, usn, department, email, phone, avatar, gpa, attendance, mentor)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (s['id'], s['name'], s['usn'], s['department'], s['email'], s['phone'], s['avatar'], s['gpa'], s['attendance'], s['mentor']))

        cursor.execute('''
        INSERT OR IGNORE INTO users (username, password, name, role, student_id, email)
        VALUES (?, 'student123', ?, 'student', ?, ?)
        ''', (s['usn'], s['name'], s['id'], s['email']))

        for t in s['trajectory']:
            cursor.execute('INSERT OR IGNORE INTO trajectories (student_id, sem, gpa, attendance) VALUES (?, ?, ?, ?)', (s['id'], t['sem'], t['gpa'], t['attendance']))

        for c in s['concerns']:
            cursor.execute('INSERT OR IGNORE INTO concerns (student_id, text) VALUES (?, ?)', (s['id'], c))

        for g in s['goals']:
            cursor.execute('INSERT OR IGNORE INTO goals (student_id, text, completed) VALUES (?, ?, ?)', (s['id'], g['text'], g['completed']))

        for sess in s['sessions']:
            cursor.execute('INSERT OR IGNORE INTO sessions (id, student_id, date, time, type, status, notes, mentor) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                           (sess['id'], s['id'], sess['date'], sess['time'], sess['type'], sess['status'], sess['notes'], sess['mentor']))

        for a in s.get('assignments', []):
            cursor.execute('''
            INSERT OR IGNORE INTO assignments (student_id, title, subject, due_date, status, score, max_score, instructions, feedback)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (s['id'], a['title'], a['subject'], a['due_date'], a['status'], a.get('score'), a.get('max_score', 100), a.get('instructions', ''), a.get('feedback', '')))

        for n in s.get('notifications', []):
            cursor.execute('''
            INSERT OR IGNORE INTO notifications (student_id, title, message, sent_by)
            VALUES (?, ?, ?, ?)
            ''', (s['id'], n['title'], n['message'], n['sent_by']))

def fetch_full_student(cursor, student_row):
    s = dict(student_row)
    sid = s['id']

    cursor.execute('SELECT sem, gpa, attendance FROM trajectories WHERE student_id = ? ORDER BY id ASC', (sid,))
    s['trajectory'] = [dict(r) for r in cursor.fetchall()]

    cursor.execute('SELECT text FROM concerns WHERE student_id = ? ORDER BY id DESC', (sid,))
    s['concerns'] = [r['text'] for r in cursor.fetchall()]

    cursor.execute('SELECT id, text, completed FROM goals WHERE student_id = ? ORDER BY id ASC', (sid,))
    s['goals'] = [{"id": r['id'], "text": r['text'], "completed": bool(r['completed'])} for r in cursor.fetchall()]

    cursor.execute('SELECT id, date, time, type, status, notes, mentor FROM sessions WHERE student_id = ? ORDER BY created_at DESC', (sid,))
    s['sessions'] = [dict(r) for r in cursor.fetchall()]

    cursor.execute('SELECT id, title, subject, due_date, status, score, max_score, instructions, feedback FROM assignments WHERE student_id = ? ORDER BY id DESC', (sid,))
    s['assignments'] = [dict(r) for r in cursor.fetchall()]

    cursor.execute('SELECT id, title, message, is_read, sent_by, created_at FROM notifications WHERE student_id = ? ORDER BY created_at DESC', (sid,))
    s['notifications'] = [dict(r) for r in cursor.fetchall()]

    return s


class EduPulseRequestHandler(http.server.SimpleHTTPRequestHandler):

    def _set_cors(self, status=200, content_type="application/json"):
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Content-Type", content_type)
        self.end_headers()

    def do_OPTIONS(self):
        self._set_cors(200)

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        if path == '/' or path == '/index.html':
            if os.path.exists('index.html'):
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                with open('index.html', 'rb') as f:
                    self.wfile.write(f.read())
                return

        conn = get_db()
        cursor = conn.cursor()

        # GET /api/mentors
        if path == '/api/mentors':
            cursor.execute("SELECT id, username, name, email FROM users WHERE role = 'mentor' ORDER BY name ASC")
            mentors = [dict(r) for r in cursor.fetchall()]
            conn.close()
            self._set_cors(200)
            self.wfile.write(json.dumps(mentors).encode())
            return

        # GET /api/students (Optional query filter ?mentor=Dr.+Aris+Vance)
        if path == '/api/students':
            mentor_filter = query.get('mentor', [None])[0]
            if mentor_filter and mentor_filter != 'ALL':
                cursor.execute('SELECT * FROM students WHERE mentor = ? ORDER BY id ASC', (urllib.parse.unquote(mentor_filter),))
            else:
                cursor.execute('SELECT * FROM students ORDER BY id ASC')
            
            rows = cursor.fetchall()
            students = [fetch_full_student(cursor, r) for r in rows]
            conn.close()

            self._set_cors(200)
            self.wfile.write(json.dumps(students).encode())
            return

        # GET /api/students/<id>
        if path.startswith('/api/students/'):
            sid = path.split('/')[-1]
            cursor.execute('SELECT * FROM students WHERE id = ?', (sid,))
            row = cursor.fetchone()
            if row:
                student = fetch_full_student(cursor, row)
                conn.close()
                self._set_cors(200)
                self.wfile.write(json.dumps(student).encode())
            else:
                conn.close()
                self._set_cors(404)
                self.wfile.write(json.dumps({"error": "Student not found"}).encode())
            return

        # GET /api/thresholds
        if path == '/api/thresholds':
            cursor.execute('SELECT high_att as highAtt, high_gpa as highGpa, med_att as medAtt, med_gpa as medGpa FROM thresholds WHERE id = 1')
            thresh = dict(cursor.fetchone())
            conn.close()
            self._set_cors(200)
            self.wfile.write(json.dumps(thresh).encode())
            return

        # GET /api/sessions
        if path == '/api/sessions':
            cursor.execute('SELECT s.*, st.name as studentName, st.avatar FROM sessions s JOIN students st ON s.student_id = st.id ORDER BY s.created_at DESC')
            sessions = [dict(r) for r in cursor.fetchall()]
            conn.close()
            self._set_cors(200)
            self.wfile.write(json.dumps(sessions).encode())
            return

        # GET /api/assignments?student_id=...
        if path == '/api/assignments':
            sid = query.get('student_id', [None])[0]
            if sid:
                cursor.execute('SELECT * FROM assignments WHERE student_id = ? ORDER BY id DESC', (sid,))
            else:
                cursor.execute('SELECT a.*, s.name as studentName FROM assignments a JOIN students s ON a.student_id = s.id ORDER BY a.id DESC')
            rows = [dict(r) for r in cursor.fetchall()]
            conn.close()
            self._set_cors(200)
            self.wfile.write(json.dumps(rows).encode())
            return

        # GET /api/notifications?student_id=...
        if path == '/api/notifications':
            sid = query.get('student_id', [None])[0]
            if sid:
                cursor.execute('SELECT * FROM notifications WHERE student_id = ? ORDER BY created_at DESC', (sid,))
            else:
                cursor.execute('SELECT * FROM notifications ORDER BY created_at DESC')
            rows = [dict(r) for r in cursor.fetchall()]
            conn.close()
            self._set_cors(200)
            self.wfile.write(json.dumps(rows).encode())
            return

        conn.close()
        self._set_cors(404)
        self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode())

    def do_POST(self):
        path = self.path
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        data = json.loads(body.decode()) if body else {}

        conn = get_db()
        cursor = conn.cursor()

        # POST /api/auth/login
        if path == '/api/auth/login':
            username = data.get('username', '').strip()
            password = data.get('password', '').strip()

            cursor.execute('SELECT * FROM users WHERE (LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)) AND password = ?', (username, username, password))
            user = cursor.fetchone()

            if user:
                user_dict = dict(user)
                del user_dict['password']

                student = None
                if user_dict['role'] == 'student' and user_dict['student_id']:
                    cursor.execute('SELECT * FROM students WHERE id = ?', (user_dict['student_id'],))
                    srow = cursor.fetchone()
                    if srow:
                        student = fetch_full_student(cursor, srow)

                conn.close()
                self._set_cors(200)
                self.wfile.write(json.dumps({
                    "success": True,
                    "user": user_dict,
                    "student": student
                }).encode())
            else:
                conn.close()
                self._set_cors(401)
                self.wfile.write(json.dumps({"success": False, "error": "Invalid User ID/USN or Password"}).encode())
            return

        # POST /api/auth/forgot-password
        if path == '/api/auth/forgot-password':
            account_id = data.get('accountId', '').strip()
            cursor.execute('SELECT * FROM users WHERE username = ? OR email = ?', (account_id, account_id))
            user = cursor.fetchone()

            if user:
                reset_code = "849201"
                cursor.execute('UPDATE users SET reset_code = ? WHERE id = ?', (reset_code, user['id']))
                conn.commit()
                conn.close()
                self._set_cors(200)
                self.wfile.write(json.dumps({
                    "success": True,
                    "message": "Password reset code generated",
                    "resetCode": reset_code,
                    "email": user['email']
                }).encode())
            else:
                conn.close()
                self._set_cors(404)
                self.wfile.write(json.dumps({"success": False, "error": "No matching account found"}).encode())
            return

        # POST /api/auth/reset-password
        if path == '/api/auth/reset-password':
            account_id = data.get('accountId', '').strip()
            code = data.get('resetCode', '').strip()
            new_password = data.get('newPassword', '').strip()

            cursor.execute('SELECT * FROM users WHERE (username = ? OR email = ?) AND reset_code = ?', (account_id, account_id, code))
            user = cursor.fetchone()

            if user:
                cursor.execute('UPDATE users SET password = ?, reset_code = NULL WHERE id = ?', (new_password, user['id']))
                conn.commit()
                conn.close()
                self._set_cors(200)
                self.wfile.write(json.dumps({"success": True, "message": "Password successfully reset!"}).encode())
            else:
                conn.close()
                self._set_cors(400)
                self.wfile.write(json.dumps({"success": False, "error": "Invalid reset code"}).encode())
            return

        # POST /api/students (Add new student + create student user account)
        if path == '/api/students':
            sid = data.get('id', 'STD-' + str(int(datetime.now().timestamp())))
            mentor_name = data.get('mentor', 'Dr. Aris Vance')

            try:
                cursor.execute('''
                INSERT INTO students (id, name, usn, department, email, phone, avatar, gpa, attendance, mentor)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (sid, data['name'], data['usn'], data['department'], data['email'], data.get('phone', ''), data.get('avatar', ''), float(data['gpa']), int(data['attendance']), mentor_name))

                cursor.execute('INSERT INTO trajectories (student_id, sem, gpa, attendance) VALUES (?, ?, ?, ?)',
                               (sid, 'Sem 1', float(data['gpa']), int(data['attendance'])))

                cursor.execute('''
                INSERT OR REPLACE INTO users (username, password, name, role, student_id, email)
                VALUES (?, 'student123', ?, 'student', ?, ?)
                ''', (data['usn'], data['name'], sid, data['email']))

                conn.commit()
                cursor.execute('SELECT * FROM students WHERE id = ?', (sid,))
                student = fetch_full_student(cursor, cursor.fetchone())
                conn.close()

                self._set_cors(201)
                self.wfile.write(json.dumps(student).encode())
            except sqlite3.IntegrityError:
                conn.close()
                self._set_cors(400)
                self.wfile.write(json.dumps({"error": f"Student with USN '{data.get('usn')}' already exists"}).encode())
            except Exception as e:
                conn.close()
                self._set_cors(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode())
            return

        # POST /api/students/<id>/goals
        if '/goals' in path and path.startswith('/api/students/'):
            parts = path.split('/')
            sid = parts[3]
            cursor.execute('INSERT INTO goals (student_id, text, completed) VALUES (?, ?, 0)', (sid, data['text']))
            conn.commit()
            gid = cursor.lastrowid
            conn.close()

            self._set_cors(201)
            self.wfile.write(json.dumps({"id": gid, "text": data['text'], "completed": False}).encode())
            return

        # POST /api/students/<id>/notes
        if '/notes' in path and path.startswith('/api/students/'):
            parts = path.split('/')
            sid = parts[3]
            cursor.execute('INSERT INTO concerns (student_id, text) VALUES (?, ?)', (sid, data['text']))
            conn.commit()
            conn.close()

            self._set_cors(201)
            self.wfile.write(json.dumps({"success": True, "text": data['text']}).encode())
            return

        # POST /api/sessions (Schedule session)
        if path == '/api/sessions':
            sess_id = 'S-' + str(int(datetime.now().timestamp()))
            sid = data.get('studentId') or data.get('student_id')
            cursor.execute('''
            INSERT INTO sessions (id, student_id, date, time, type, status, notes, mentor)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (sess_id, sid, data['date'], data['time'], data['type'], 'Scheduled', data.get('notes', ''), data.get('mentor', 'Faculty Mentor')))
            
            cursor.execute('''
            INSERT INTO notifications (student_id, title, message, sent_by)
            VALUES (?, ?, ?, ?)
            ''', (sid, f"Mentorship Session Scheduled ({data['type']})", f"A 1-on-1 session is scheduled for {data['date']} at {data['time']}.", data.get('mentor', 'Faculty Mentor')))

            conn.commit()
            conn.close()

            self._set_cors(201)
            self.wfile.write(json.dumps({"id": sess_id, "success": True}).encode())
            return

        # POST /api/assignments
        if path == '/api/assignments':
            cursor.execute('''
            INSERT INTO assignments (student_id, title, subject, due_date, status, instructions, max_score)
            VALUES (?, ?, ?, ?, 'Pending', ?, ?)
            ''', (data['studentId'], data['title'], data['subject'], data['dueDate'], data.get('instructions', ''), float(data.get('maxScore', 100))))
            
            aid = cursor.lastrowid
            cursor.execute('''
            INSERT INTO notifications (student_id, title, message, sent_by)
            VALUES (?, ?, ?, ?)
            ''', (data['studentId'], f"New Remedial Assignment: {data['title']}", f"Practice assignment assigned in {data['subject']}. Due by {data['dueDate']}.", "Faculty Mentor"))

            conn.commit()
            conn.close()

            self._set_cors(201)
            self.wfile.write(json.dumps({"id": aid, "success": True}).encode())
            return

        # POST /api/notifications
        if path == '/api/notifications':
            cursor.execute('''
            INSERT INTO notifications (student_id, title, message, sent_by)
            VALUES (?, ?, ?, ?)
            ''', (data['studentId'], data['title'], data['message'], data.get('sentBy', 'Faculty Advisor')))
            conn.commit()
            conn.close()

            self._set_cors(201)
            self.wfile.write(json.dumps({"success": True}).encode())
            return

        # POST /api/interventions/email
        if path == '/api/interventions/email':
            conn.close()
            self._set_cors(200)
            self.wfile.write(json.dumps({"success": True, "message": "Email alert dispatched successfully"}).encode())
            return

        # POST /api/import/json
        if path == '/api/import/json':
            if 'students' in data and isinstance(data['students'], list):
                cursor.execute('DELETE FROM students')
                cursor.execute('DELETE FROM trajectories')
                cursor.execute('DELETE FROM concerns')
                cursor.execute('DELETE FROM goals')
                cursor.execute('DELETE FROM sessions')
                cursor.execute('DELETE FROM assignments')
                cursor.execute('DELETE FROM notifications')
                seed_mock_data(cursor)
                conn.commit()
            conn.close()
            self._set_cors(200)
            self.wfile.write(json.dumps({"success": True, "message": "Data restored to database"}).encode())
            return

        conn.close()
        self._set_cors(404)
        self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode())

    def do_PUT(self):
        path = self.path
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        data = json.loads(body.decode()) if body else {}

        conn = get_db()
        cursor = conn.cursor()

        # PUT /api/thresholds
        if path == '/api/thresholds':
            cursor.execute('''
            UPDATE thresholds
            SET high_att = ?, high_gpa = ?, med_att = ?, med_gpa = ?
            WHERE id = 1
            ''', (int(data['highAtt']), float(data['highGpa']), int(data['medAtt']), float(data['medGpa'])))
            conn.commit()
            conn.close()

            self._set_cors(200)
            self.wfile.write(json.dumps({"success": True, "thresholds": data}).encode())
            return

        # PUT /api/auth/change-password
        if path == '/api/auth/change-password':
            user_id = data.get('userId')
            new_password = data.get('newPassword')
            cursor.execute('UPDATE users SET password = ? WHERE id = ?', (new_password, user_id))
            conn.commit()
            conn.close()

            self._set_cors(200)
            self.wfile.write(json.dumps({"success": True, "message": "Password changed successfully"}).encode())
            return

        conn.close()
        self._set_cors(404)

    def do_PATCH(self):
        path = self.path
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        data = json.loads(body.decode()) if body else {}

        conn = get_db()
        cursor = conn.cursor()

        # PATCH /api/goals/<id>
        if path.startswith('/api/goals/'):
            gid = int(path.split('/')[-1])
            cursor.execute('UPDATE goals SET completed = CASE WHEN completed = 1 THEN 0 ELSE 1 END WHERE id = ?', (gid,))
            conn.commit()
            conn.close()

            self._set_cors(200)
            self.wfile.write(json.dumps({"success": True}).encode())
            return

        # PATCH /api/sessions/<id>
        if path.startswith('/api/sessions/'):
            sess_id = path.split('/')[-1]
            status = data.get('status', 'Completed')
            cursor.execute('UPDATE sessions SET status = ? WHERE id = ?', (status, sess_id))
            conn.commit()
            conn.close()

            self._set_cors(200)
            self.wfile.write(json.dumps({"success": True}).encode())
            return

        # PATCH /api/assignments/<id>
        if path.startswith('/api/assignments/'):
            aid = int(path.split('/')[-1])
            if 'status' in data and data['status'] == 'Submitted':
                cursor.execute("UPDATE assignments SET status = 'Submitted' WHERE id = ?", (aid,))
            elif 'score' in data:
                score = float(data['score'])
                feedback = data.get('feedback', '')
                cursor.execute("UPDATE assignments SET status = 'Graded', score = ?, feedback = ? WHERE id = ?", (score, feedback, aid))
            conn.commit()
            conn.close()

            self._set_cors(200)
            self.wfile.write(json.dumps({"success": True}).encode())
            return

        # PATCH /api/notifications/<id>/read
        if path.startswith('/api/notifications/') and path.endswith('/read'):
            nid = int(path.split('/')[-2])
            cursor.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (nid,))
            conn.commit()
            conn.close()

            self._set_cors(200)
            self.wfile.write(json.dumps({"success": True}).encode())
            return

        conn.close()
        self._set_cors(404)

    def do_DELETE(self):
        path = self.path
        conn = get_db()
        cursor = conn.cursor()

        # DELETE /api/goals/<id>
        if path.startswith('/api/goals/'):
            gid = int(path.split('/')[-1])
            cursor.execute('DELETE FROM goals WHERE id = ?', (gid,))
            conn.commit()
            conn.close()

            self._set_cors(200)
            self.wfile.write(json.dumps({"success": True}).encode())
            return

        # DELETE /api/students/<id> (Passout or graduation deletion)
        if path.startswith('/api/students/'):
            sid = path.split('/')[-1]
            cursor.execute('DELETE FROM users WHERE student_id = ?', (sid,))
            cursor.execute('DELETE FROM students WHERE id = ?', (sid,))
            conn.commit()
            conn.close()

            self._set_cors(200)
            self.wfile.write(json.dumps({"success": True, "message": f"Passout student {sid} removed from database"}).encode())
            return

        conn.close()
        self._set_cors(404)

if __name__ == '__main__':
    init_db()
    print(f"==================================================")
    print(f"EduPulse REST API Server running at http://localhost:{PORT}")
    print(f"SQLite DB initialized: {os.path.abspath(DB_FILE)}")
    print(f"==================================================")
    
    socketserver.TCPServer.allow_reuse_address = True
    server = socketserver.TCPServer(("", PORT), EduPulseRequestHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.server_close()
