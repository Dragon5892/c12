#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Educational Bot - نظام البوت التعليمي
@author AI Assistant  
@version 2.0 - Fixed Version
@updated for Replit compatibility and database issues
"""

from flask import Flask, render_template, request, jsonify, session, send_from_directory
from flask_cors import CORS
import os
import json
import sqlite3
import hashlib
import time
import uuid
import requests
from datetime import datetime, timedelta
import logging

# إعداد التطبيق
app = Flask(__name__)
app.secret_key = os.urandom(24)  # مفتاح سري آمن

# تمكين CORS
CORS(app)

# إعداد السجلات
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# إعدادات قاعدة البيانات - Fixed for absolute path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, 'database', 'educational_bot.db')

# إعدادات Gemini AI
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', 'your-gemini-api-key-here')
GEMINI_API_URL = 'https://generativelanguage.googleapis.com/v1beta/models/gemini-pro:generateContent'

# إعدادات الأمان
MAX_LOGIN_ATTEMPTS = 3
BLOCKED_IPS_FILE = 'blocked_ips.json'
ADMIN_SESSION_TIMEOUT = 1800  # 30 دقيقة

# الامتدادات المسموحة للملفات
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'doc', 'docx', 'jpg', 'jpeg', 'png', 'gif'}

# مجلد رفع الملفات
UPLOAD_FOLDER = 'uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def init_database():
    """إنشاء قاعدة البيانات والجداول - Fixed Version"""
    try:
        # إنشاء مجلد قاعدة البيانات
        db_dir = os.path.dirname(DATABASE_PATH)
        os.makedirs(db_dir, exist_ok=True)

        logger.info(f"Initializing database at: {DATABASE_PATH}")

        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()

        # جدول المدراء
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # جدول الفرق الدراسية
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS grades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # جدول الفصول الدراسية
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS semesters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # جدول الأقسام
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS departments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # جدول المحادثات
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                user_question TEXT NOT NULL,
                bot_response TEXT NOT NULL,
                grade_id INTEGER,
                semester_id INTEGER,
                department_id TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (grade_id) REFERENCES grades (id),
                FOREIGN KEY (semester_id) REFERENCES semesters (id)
            )
        """)

        # جدول الملفات المرفوعة
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS uploaded_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                grade_id INTEGER,
                semester_id INTEGER,
                department_id INTEGER,
                upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                file_size INTEGER,
                FOREIGN KEY (grade_id) REFERENCES grades (id),
                FOREIGN KEY (semester_id) REFERENCES semesters (id),
                FOREIGN KEY (department_id) REFERENCES departments (id)
            )
        """)

        # جدول محاولات تسجيل الدخول
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS login_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ip_address TEXT NOT NULL,
                username TEXT,
                attempt_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                success BOOLEAN DEFAULT FALSE
            )
        """)

        # إدراج البيانات الأولية إذا لم تكن موجودة
        insert_initial_data(cursor)

        conn.commit()
        conn.close()

        logger.info("Database initialized successfully")
        return True

    except Exception as e:
        logger.error(f"Database initialization error: {str(e)}")
        return False

def insert_initial_data(cursor):
    """إدراج البيانات الأولية"""

    # إدراج مدير افتراضي
    admin_username = 'admin'
    admin_password = 'admin123'  # يجب تغييرها في الإنتاج
    password_hash = hashlib.sha256(admin_password.encode()).hexdigest()

    cursor.execute('SELECT COUNT(*) FROM admins WHERE username = ?', (admin_username,))
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            'INSERT INTO admins (username, password_hash) VALUES (?, ?)',
            (admin_username, password_hash)
        )

    # إدراج الفرق الدراسية
    grades = ['الفرقة الأولى', 'الفرقة الثانية', 'الفرقة الثالثة', 'الفرقة الرابعة']
    for grade in grades:
        cursor.execute('SELECT COUNT(*) FROM grades WHERE name = ?', (grade,))
        if cursor.fetchone()[0] == 0:
            cursor.execute('INSERT INTO grades (name) VALUES (?)', (grade,))

    # إدراج الفصول الدراسية
    semesters = ['الفصل الدراسي الأول', 'الفصل الدراسي الثاني']
    for semester in semesters:
        cursor.execute('SELECT COUNT(*) FROM semesters WHERE name = ?', (semester,))
        if cursor.fetchone()[0] == 0:
            cursor.execute('INSERT INTO semesters (name) VALUES (?)', (semester,))

    # إدراج الأقسام
    departments = [
        'قسم علوم الحاسوب', 
        'قسم نظم المعلومات', 
        'قسم الرياضيات', 
        'قسم الفيزياء',
        'قسم الكيمياء',
        'قسم اللغة العربية',
        'قسم اللغة الإنجليزية'
    ]
    for department in departments:
        cursor.execute('SELECT COUNT(*) FROM departments WHERE name = ?', (department,))
        if cursor.fetchone()[0] == 0:
            cursor.execute('INSERT INTO departments (name) VALUES (?)', (department,))

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/<action>', methods=['GET', 'POST'])
def api_handler(action):
    """معالج API الرئيسي - Fixed with better error handling"""
    try:
        logger.info(f"API call: {action}")

        if action == 'get_grades':
            return get_grades()
        elif action == 'get_semesters':
            return get_semesters()
        elif action == 'get_departments':
            return get_departments()
        elif action == 'ask_question':
            return ask_question()
        elif action == 'admin_login':
            return admin_login()
        elif action == 'admin_logout':
            return admin_logout()
        elif action == 'validate_admin_session':
            return validate_admin_session()
        elif action == 'upload_file':
            return upload_file()
        elif action == 'get_conversation_history':
            return get_conversation_history()
        else:
            return jsonify({'success': False, 'message': 'عملية غير مدعومة'})

    except Exception as e:
        logger.error(f"API error in {action}: {str(e)}")
        return jsonify({'success': False, 'message': f'حدث خطأ في الخادم: {str(e)}'})

def get_grades():
    """الحصول على الفرق الدراسية - Fixed Version"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT id, name FROM grades ORDER BY id')
        grades = [{'id': row[0], 'name': row[1]} for row in cursor.fetchall()]
        conn.close()

        logger.info(f"Retrieved {len(grades)} grades")
        return jsonify({'success': True, 'data': grades})

    except Exception as e:
        logger.error(f"Error getting grades: {str(e)}")
        return jsonify({'success': False, 'message': f'خطأ في تحميل الفرق: {str(e)}'})

def get_semesters():
    """الحصول على الفصول الدراسية - Fixed Version"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT id, name FROM semesters ORDER BY id')
        semesters = [{'id': row[0], 'name': row[1]} for row in cursor.fetchall()]
        conn.close()

        logger.info(f"Retrieved {len(semesters)} semesters")
        return jsonify({'success': True, 'data': semesters})

    except Exception as e:
        logger.error(f"Error getting semesters: {str(e)}")
        return jsonify({'success': False, 'message': f'خطأ في تحميل الفصول: {str(e)}'})

def get_departments():
    """الحصول على الأقسام - Fixed Version"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT id, name FROM departments ORDER BY id')
        departments = [{'id': row[0], 'name': row[1]} for row in cursor.fetchall()]
        conn.close()

        logger.info(f"Retrieved {len(departments)} departments")
        return jsonify({'success': True, 'data': departments})

    except Exception as e:
        logger.error(f"Error getting departments: {str(e)}")
        return jsonify({'success': False, 'message': f'خطأ في تحميل الأقسام: {str(e)}'})

def ask_question():
    """معالجة سؤال الطالب"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': 'لا توجد بيانات'})

        question = data.get('question', '').strip()
        if not question:
            return jsonify({'success': False, 'message': 'السؤال فارغ'})

        grade_id = data.get('grade_id')
        semester_id = data.get('semester_id') 
        department_id = data.get('department_id')
        session_id = data.get('session_id', str(uuid.uuid4()))

        # الحصول على الرد من AI
        ai_response = get_ai_response(question, grade_id, semester_id, department_id)

        # حفظ المحادثة في قاعدة البيانات
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO conversations 
            (session_id, user_question, bot_response, grade_id, semester_id, department_id)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (session_id, question, ai_response, grade_id, semester_id, department_id))
        conn.commit()
        conn.close()

        return jsonify({
            'success': True,
            'response': ai_response,
            'session_id': session_id
        })

    except Exception as e:
        logger.error(f"Error in ask_question: {str(e)}")
        return jsonify({'success': False, 'message': 'حدث خطأ في معالجة السؤال'})

def get_ai_response(question, grade_id=None, semester_id=None, department_id=None):
    """الحصول على رد من الذكاء الاصطناعي"""
    try:
        # إنشاء السياق بناءً على المعطيات
        context = "أنت مساعد تعليمي ذكي للطلاب. "

        if grade_id:
            conn = sqlite3.connect(DATABASE_PATH)
            cursor = conn.cursor()
            cursor.execute('SELECT name FROM grades WHERE id = ?', (grade_id,))
            grade = cursor.fetchone()
            if grade:
                context += f"الطالب في {grade[0]}. "
            conn.close()

        if semester_id:
            conn = sqlite3.connect(DATABASE_PATH)
            cursor = conn.cursor()
            cursor.execute('SELECT name FROM semesters WHERE id = ?', (semester_id,))
            semester = cursor.fetchone()
            if semester:
                context += f"في {semester[0]}. "
            conn.close()

        if department_id:
            conn = sqlite3.connect(DATABASE_PATH)
            cursor = conn.cursor()
            cursor.execute('SELECT name FROM departments WHERE id = ?', (department_id,))
            department = cursor.fetchone()
            if department:
                context += f"من {department[0]}. "
            conn.close()

        context += "قدم إجابة مفيدة ودقيقة باللغة العربية."

        # إذا كان Gemini API متوفر، استخدمه
        if GEMINI_API_KEY and GEMINI_API_KEY != 'your-gemini-api-key-here':
            headers = {
                'Content-Type': 'application/json',
            }

            payload = {
                'contents': [{
                    'parts': [{
                        'text': f"{context}\n\nالسؤال: {question}"
                    }]
                }]
            }

            response = requests.post(
                f"{GEMINI_API_URL}?key={GEMINI_API_KEY}",
                headers=headers,
                json=payload,
                timeout=30
            )

            if response.status_code == 200:
                result = response.json()
                if 'candidates' in result and result['candidates']:
                    return result['candidates'][0]['content']['parts'][0]['text']

        # رد افتراضي إذا لم يكن API متوفر
        return f"شكراً لسؤالك: '{question}'. هذا نظام تعليمي تجريبي. للحصول على إجابات دقيقة، يرجى التواصل مع المدرسين أو استخدام المصادر التعليمية الرسمية."

    except Exception as e:
        logger.error(f"Error getting AI response: {str(e)}")
        return "عذراً، حدث خطأ في معالجة سؤالك. يرجى المحاولة مرة أخرى."

def admin_login():
    """تسجيل دخول المدير"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': 'لا توجد بيانات'})

        username = data.get('username', '').strip()
        password = data.get('password', '').strip()

        if not username or not password:
            return jsonify({'success': False, 'message': 'اسم المستخدم وكلمة المرور مطلوبان'})

        # التحقق من IP المحظور
        client_ip = request.environ.get('HTTP_X_FORWARDED_FOR', request.environ.get('REMOTE_ADDR'))
        if is_ip_blocked(client_ip):
            return jsonify({'success': False, 'message': 'IP محظور مؤقتاً'})

        # تسجيل محاولة تسجيل الدخول
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()

        # التحقق من بيانات المدير
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        cursor.execute(
            'SELECT id FROM admins WHERE username = ? AND password_hash = ?',
            (username, password_hash)
        )
        admin = cursor.fetchone()

        if admin:
            # تسجيل دخول ناجح
            session['admin_id'] = admin[0]
            session['login_time'] = time.time()
            session['admin_username'] = username

            cursor.execute(
                'INSERT INTO login_attempts (ip_address, username, success) VALUES (?, ?, ?)',
                (client_ip, username, True)
            )
            conn.commit()
            conn.close()

            return jsonify({'success': True, 'message': 'تم تسجيل الدخول بنجاح'})
        else:
            # تسجيل دخول فاشل
            cursor.execute(
                'INSERT INTO login_attempts (ip_address, username, success) VALUES (?, ?, ?)',
                (client_ip, username, False)
            )
            conn.commit()
            conn.close()

            return jsonify({'success': False, 'message': 'اسم المستخدم أو كلمة المرور غير صحيحة'})

    except Exception as e:
        logger.error(f"Error in admin_login: {str(e)}")
        return jsonify({'success': False, 'message': 'حدث خطأ في تسجيل الدخول'})

def admin_logout():
    """تسجيل خروج المدير"""
    session.clear()
    return jsonify({'success': True, 'message': 'تم تسجيل الخروج بنجاح'})

def validate_admin_session():
    """التحقق من صحة جلسة المدير - Fixed Version"""
    try:
        if 'admin_id' in session and 'login_time' in session:
            # التحقق من انتهاء الجلسة
            if time.time() - session['login_time'] < ADMIN_SESSION_TIMEOUT:
                return jsonify({'success': True, 'admin_username': session.get('admin_username', 'admin')})
            else:
                session.clear()
                return jsonify({'success': False, 'message': 'انتهت صلاحية الجلسة'})
        else:
            return jsonify({'success': False, 'message': 'غير مسجل الدخول'})

    except Exception as e:
        logger.error(f"Error validating admin session: {str(e)}")
        return jsonify({'success': False, 'message': f'خطأ في التحقق من الجلسة: {str(e)}'})

def is_ip_blocked(ip_address):
    """التحقق من حظر IP"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()

        # عدد المحاولات الفاشلة في آخر ساعة
        one_hour_ago = datetime.now() - timedelta(hours=1)
        cursor.execute("""
            SELECT COUNT(*) FROM login_attempts 
            WHERE ip_address = ? AND success = FALSE AND attempt_time > ?
        """, (ip_address, one_hour_ago))

        failed_attempts = cursor.fetchone()[0]
        conn.close()

        return failed_attempts >= MAX_LOGIN_ATTEMPTS

    except Exception as e:
        logger.error(f"Error checking IP block: {str(e)}")
        return False

def upload_file():
    """رفع ملف"""
    try:
        if 'admin_id' not in session:
            return jsonify({'success': False, 'message': 'غير مصرح لك'})

        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'لم يتم اختيار ملف'})

        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'لم يتم اختيار ملف'})

        if file and allowed_file(file.filename):
            filename = str(uuid.uuid4()) + '.' + file.filename.rsplit('.', 1)[1].lower()
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)

            # حفظ معلومات الملف في قاعدة البيانات
            conn = sqlite3.connect(DATABASE_PATH)
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO uploaded_files 
                (filename, original_filename, grade_id, semester_id, department_id, file_size)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                filename,
                file.filename,
                request.form.get('grade_id'),
                request.form.get('semester_id'),
                request.form.get('department_id'),
                os.path.getsize(file_path)
            ))
            conn.commit()
            conn.close()

            return jsonify({'success': True, 'filename': filename, 'message': 'تم رفع الملف بنجاح'})
        else:
            return jsonify({'success': False, 'message': 'نوع الملف غير مسموح'})

    except Exception as e:
        logger.error(f"Error uploading file: {str(e)}")
        return jsonify({'success': False, 'message': 'حدث خطأ في رفع الملف'})

def get_conversation_history():
    """الحصول على تاريخ المحادثات"""
    try:
        if 'admin_id' not in session:
            return jsonify({'success': False, 'message': 'غير مصرح لك'})

        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.id, c.session_id, c.user_question, c.bot_response, 
                   g.name as grade_name, s.name as semester_name, d.name as department_name,
                   c.created_at
            FROM conversations c
            LEFT JOIN grades g ON c.grade_id = g.id
            LEFT JOIN semesters s ON c.semester_id = s.id  
            LEFT JOIN departments d ON c.department_id = d.id
            ORDER BY c.created_at DESC
            LIMIT 100
        """)

        conversations = []
        for row in cursor.fetchall():
            conversations.append({
                'id': row[0],
                'session_id': row[1],
                'question': row[2],
                'response': row[3],
                'grade': row[4],
                'semester': row[5],
                'department': row[6],
                'created_at': row[7]
            })

        conn.close()
        return jsonify({'success': True, 'data': conversations})

    except Exception as e:
        logger.error(f"Error getting conversation history: {str(e)}")
        return jsonify({'success': False, 'message': 'حدث خطأ في تحميل تاريخ المحادثات'})

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """عرض الملفات المرفوعة"""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# Initialize database when module is imported (Replit compatibility)
init_database()



# ====================  API HANDLERS - FIXED VERSION  ====================

@app.route('/api', methods=['GET', 'POST'])
@app.route('/api/<action>', methods=['GET', 'POST'])
def api_handler(action=None):
    """معالج API الرئيسي - نسخة مصححة"""
    try:
        if not action:
            action = request.args.get('action') or request.form.get('action')

        if not action:
            return jsonify({'success': False, 'message': 'لم يتم تحديد الإجراء المطلوب'})

        logger.info(f"API Request: {action}")

        if action == 'get_grades':
            return get_grades()
        elif action == 'get_semesters':
            return get_semesters()
        elif action == 'get_departments':
            return get_departments()
        elif action == 'chat':
            return handle_chat()
        elif action == 'admin_login':
            return admin_login()
        elif action == 'admin_logout':
            return admin_logout()
        elif action == 'check_admin_session':
            return check_admin_session()
        elif action == 'get_conversations':
            return get_conversation_history()
        elif action == 'upload_file':
            return upload_file()
        else:
            return jsonify({'success': False, 'message': f'إجراء غير معروف: {action}'})

    except Exception as e:
        logger.error(f"API Error: {str(e)}")
        return jsonify({'success': False, 'message': 'حدث خطأ في الخادم'})

def get_grades():
    """الحصول على الفرق الدراسية"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT id, name FROM grades ORDER BY name')
        grades = [{'id': row[0], 'name': row[1]} for row in cursor.fetchall()]
        conn.close()
        return jsonify({'success': True, 'data': grades})
    except Exception as e:
        logger.error(f"Error getting grades: {str(e)}")
        return jsonify({'success': False, 'message': 'خطأ في جلب البيانات'})

def get_semesters():
    """الحصول على الفصول الدراسية"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT id, name FROM semesters ORDER BY name')
        semesters = [{'id': row[0], 'name': row[1]} for row in cursor.fetchall()]
        conn.close()
        return jsonify({'success': True, 'data': semesters})
    except Exception as e:
        logger.error(f"Error getting semesters: {str(e)}")
        return jsonify({'success': False, 'message': 'خطأ في جلب البيانات'})

def get_departments():
    """الحصول على الأقسام"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT id, name FROM departments ORDER BY name')
        departments = [{'id': row[0], 'name': row[1]} for row in cursor.fetchall()]
        conn.close()
        return jsonify({'success': True, 'data': departments})
    except Exception as e:
        logger.error(f"Error getting departments: {str(e)}")
        return jsonify({'success': False, 'message': 'خطأ في جلب البيانات'})

def handle_chat():
    """معالجة المحادثة"""
    try:
        user_message = request.form.get('message', '').strip()
        session_id = request.form.get('session_id', '')
        grade_id = request.form.get('grade_id')
        semester_id = request.form.get('semester_id')
        department_id = request.form.get('department_id')

        if not user_message:
            return jsonify({'success': False, 'message': 'لم يتم إدخال رسالة'})

        bot_response = f"شكراً لسؤالك: '{user_message}'. نحن نعمل على تطوير نظام الذكاء الاصطناعي لتقديم إجابات أفضل."

        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO conversations (session_id, user_question, bot_response, grade_id, semester_id, department_id)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (session_id, user_message, bot_response, grade_id, semester_id, department_id))
        conn.commit()
        conn.close()

        return jsonify({
            'success': True,
            'message': bot_response,
            'session_id': session_id
        })

    except Exception as e:
        logger.error(f"Error in chat: {str(e)}")
        return jsonify({'success': False, 'message': 'حدث خطأ في المحادثة'})

def admin_login():
    """تسجيل دخول المدير"""
    try:
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        if not username or not password:
            return jsonify({'success': False, 'message': 'يرجى إدخال اسم المستخدم وكلمة المرور'})

        password_hash = hashlib.sha256(password.encode()).hexdigest()

        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('SELECT id FROM admins WHERE username = ? AND password_hash = ?', 
                      (username, password_hash))
        admin = cursor.fetchone()
        conn.close()

        if admin:
            session['admin_id'] = admin[0]
            session['admin_username'] = username
            session['admin_login_time'] = datetime.now().timestamp()
            return jsonify({'success': True, 'message': 'تم تسجيل الدخول بنجاح'})
        else:
            return jsonify({'success': False, 'message': 'اسم المستخدم أو كلمة المرور غير صحيحة'})

    except Exception as e:
        logger.error(f"Error in admin login: {str(e)}")
        return jsonify({'success': False, 'message': 'حدث خطأ في تسجيل الدخول'})

def admin_logout():
    """تسجيل خروج المدير"""
    try:
        session.clear()
        return jsonify({'success': True, 'message': 'تم تسجيل الخروج بنجاح'})
    except Exception as e:
        logger.error(f"Error in admin logout: {str(e)}")
        return jsonify({'success': False, 'message': 'حدث خطأ في تسجيل الخروج'})

def check_admin_session():
    """التحقق من جلسة المدير"""
    try:
        if 'admin_id' in session:
            login_time = session.get('admin_login_time', 0)
            if time.time() - login_time > ADMIN_SESSION_TIMEOUT:
                session.clear()
                return jsonify({'success': False, 'logged_in': False, 'message': 'انتهت صلاحية الجلسة'})

            return jsonify({
                'success': True, 
                'logged_in': True, 
                'username': session.get('admin_username', '')
            })
        else:
            return jsonify({'success': True, 'logged_in': False})
    except Exception as e:
        logger.error(f"Error checking admin session: {str(e)}")
        return jsonify({'success': False, 'logged_in': False, 'message': 'خطأ في التحقق من الجلسة'})

if __name__ == '__main__':
    # تشغيل التطبيق
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
