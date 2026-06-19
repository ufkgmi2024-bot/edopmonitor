from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import json
import os
from datetime import datetime
import shutil
from werkzeug.utils import secure_filename
import base64
from PIL import Image
import io

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'

# Конфигурация
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# JSON файлдардын жолдору
DATA_DIR = 'data'
USERS_FILE = os.path.join(DATA_DIR, 'users.json')
DEPARTMENTS_FILE = os.path.join(DATA_DIR, 'departments.json')
TOPICS_FILE = os.path.join(DATA_DIR, 'topics.json')
ATTENDANCE_FILE = os.path.join(DATA_DIR, 'attendance.json')

# Папкаларды түзүү
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# --- JSON менен иштөө функциялары ---
def read_json(file_path):
    if not os.path.exists(file_path):
        return []
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def write_json(file_path, data):
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# --- User классы ---
class User(UserMixin):
    def __init__(self, id, username, password, role, department=None):
        self.id = id
        self.username = username
        self.password = password
        self.role = role
        self.department = department

@login_manager.user_loader
def load_user(user_id):
    users = read_json(USERS_FILE)
    for user in users:
        if str(user['id']) == user_id:
            return User(user['id'], user['username'], user['password'], user['role'], user.get('department'))
    return None

# --- Баштапкы маалыматтарды түзүү ---
def init_data():
    # Админ түзүү
    users = read_json(USERS_FILE)
    if not users:
        users = [
            {
                'id': 1,
                'username': 'admin',
                'password': 'admin123',
                'role': 'admin'
            }
        ]
        write_json(USERS_FILE, users)
    
    if not os.path.exists(DEPARTMENTS_FILE):
        write_json(DEPARTMENTS_FILE, [])
    
    if not os.path.exists(TOPICS_FILE):
        write_json(TOPICS_FILE, [])
    
    if not os.path.exists(ATTENDANCE_FILE):
        write_json(ATTENDANCE_FILE, [])

init_data()

# --- Маршруттар ---
@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        users = read_json(USERS_FILE)
        for user in users:
            if user['username'] == username and user['password'] == password:
                user_obj = User(user['id'], user['username'], user['password'], user['role'], user.get('department'))
                login_user(user_obj)
                session['user_role'] = user['role']
                session['username'] = user['username']
                
                if user['role'] == 'admin':
                    return redirect(url_for('admin_dashboard'))
                else:
                    return redirect(url_for('teacher_dashboard'))
        
        flash('Логин же пароль туура эмес!', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for('login'))

# --- Админ панели ---
@app.route('/admin')
@login_required
def admin_dashboard():
    if session.get('user_role') != 'admin':
        flash('Бул бөлүмгө кирүү укугу жок!', 'danger')
        return redirect(url_for('login'))
    
    departments = read_json(DEPARTMENTS_FILE)
    topics = read_json(TOPICS_FILE)
    attendance = read_json(ATTENDANCE_FILE)
    users = read_json(USERS_FILE)
    
    return render_template('admin_dashboard.html', 
                         departments=departments, 
                         topics=topics, 
                         attendance=attendance,
                         users=users)

@app.route('/admin/add_department', methods=['POST'])
@login_required
def add_department():
    if session.get('user_role') != 'admin':
        return jsonify({'error': 'Укук жок'}), 403
    
    name = request.form.get('name')
    if not name:
        return jsonify({'error': 'Кафедранын аты керек'}), 400
    
    departments = read_json(DEPARTMENTS_FILE)
    new_dept = {
        'id': len(departments) + 1,
        'name': name,
        'created_at': datetime.now().isoformat()
    }
    departments.append(new_dept)
    write_json(DEPARTMENTS_FILE, departments)
    
    return jsonify({'success': True, 'department': new_dept})

@app.route('/admin/delete_department/<int:dept_id>', methods=['POST'])
@login_required
def delete_department(dept_id):
    if session.get('user_role') != 'admin':
        return jsonify({'error': 'Укук жок'}), 403
    
    departments = read_json(DEPARTMENTS_FILE)
    departments = [d for d in departments if d['id'] != dept_id]
    write_json(DEPARTMENTS_FILE, departments)
    
    # Кафедрага тиешелүү темаларды өчүрүү
    topics = read_json(TOPICS_FILE)
    topics = [t for t in topics if t['department_id'] != dept_id]
    write_json(TOPICS_FILE, topics)
    
    return jsonify({'success': True})

@app.route('/admin/add_teacher', methods=['POST'])
@login_required
def add_teacher():
    if session.get('user_role') != 'admin':
        return jsonify({'error': 'Укук жок'}), 403
    
    username = request.form.get('username')
    password = request.form.get('password')
    department_id = int(request.form.get('department_id'))
    
    users = read_json(USERS_FILE)
    
    # Логин текшерүү
    for user in users:
        if user['username'] == username:
            return jsonify({'error': 'Бул логин колдонулуп жатат'}), 400
    
    new_teacher = {
        'id': max([u['id'] for u in users], default=0) + 1,
        'username': username,
        'password': password,
        'role': 'teacher',
        'department': department_id
    }
    users.append(new_teacher)
    write_json(USERS_FILE, users)
    
    return jsonify({'success': True, 'teacher': new_teacher})

@app.route('/admin/add_topic', methods=['POST'])
@login_required
def add_topic():
    if session.get('user_role') != 'admin':
        return jsonify({'error': 'Укук жок'}), 403
    
    department_id = int(request.form.get('department_id'))
    name = request.form.get('name')
    start_date = request.form.get('start_date')
    end_date = request.form.get('end_date')
    
    topics = read_json(TOPICS_FILE)
    new_topic = {
        'id': len(topics) + 1,
        'department_id': department_id,
        'name': name,
        'start_date': start_date,
        'end_date': end_date,
        'created_at': datetime.now().isoformat()
    }
    topics.append(new_topic)
    write_json(TOPICS_FILE, topics)
    
    return jsonify({'success': True, 'topic': new_topic})

@app.route('/admin/delete_topic/<int:topic_id>', methods=['POST'])
@login_required
def delete_topic(topic_id):
    if session.get('user_role') != 'admin':
        return jsonify({'error': 'Укук жок'}), 403
    
    topics = read_json(TOPICS_FILE)
    topics = [t for t in topics if t['id'] != topic_id]
    write_json(TOPICS_FILE, topics)
    
    return jsonify({'success': True})

@app.route('/admin/view_attendance')
@login_required
def view_attendance():
    if session.get('user_role') != 'admin':
        return jsonify({'error': 'Укук жок'}), 403
    
    attendance = read_json(ATTENDANCE_FILE)
    return jsonify(attendance)

# --- Окутуучу панели ---
@app.route('/teacher')
@login_required
def teacher_dashboard():
    if session.get('user_role') != 'teacher':
        flash('Бул бөлүмгө кирүү укугу жок!', 'danger')
        return redirect(url_for('login'))
    
    users = read_json(USERS_FILE)
    current_user_data = None
    for user in users:
        if user['username'] == session.get('username'):
            current_user_data = user
            break
    
    if not current_user_data:
        flash('Колдонуучу табылган жок!', 'danger')
        return redirect(url_for('login'))
    
    department_id = current_user_data.get('department')
    departments = read_json(DEPARTMENTS_FILE)
    topics = read_json(TOPICS_FILE)
    
    # Окутуучунун кафедрасын табуу
    dept_name = None
    for dept in departments:
        if dept['id'] == department_id:
            dept_name = dept['name']
            break
    
    # Окутуучунун кафедрасындагы темалар
    dept_topics = [t for t in topics if t['department_id'] == department_id]
    
    return render_template('teacher_dashboard.html',
                         department_id=department_id,
                         department_name=dept_name,
                         topics=dept_topics)

@app.route('/teacher/capture', methods=['POST'])
@login_required
def capture_photo():
    if session.get('user_role') != 'teacher':
        return jsonify({'error': 'Укук жок'}), 403
    
    data = request.get_json()
    image_data = data.get('image')
    topic_id = data.get('topic_id')
    
    if not image_data or not topic_id:
        return jsonify({'error': 'Маалымат жетишсиз'}), 400
    
    # Сүрөттү сактоо
    try:
        # Base64 декоддоо
        header, encoded = image_data.split(',', 1)
        image_bytes = base64.b64decode(encoded)
        
        # Датаны алуу
        today = datetime.now().strftime('%Y-%m-%d')
        timestamp = datetime.now().strftime('%H%M%S')
        
        # Теманы табуу
        topics = read_json(TOPICS_FILE)
        topic = None
        for t in topics:
            if t['id'] == int(topic_id):
                topic = t
                break
        
        if not topic:
            return jsonify({'error': 'Тема табылган жок'}), 404
        
        # Кафедраны табуу
        departments = read_json(DEPARTMENTS_FILE)
        dept_name = None
        for d in departments:
            if d['id'] == topic['department_id']:
                dept_name = d['name'].replace(' ', '_')
                break
        
        if not dept_name:
            dept_name = 'unknown'
        
        # Папка түзүү: static/uploads/attendance/кафедра/тема/дата/
        upload_path = os.path.join('static/uploads/attendance', dept_name, topic['name'].replace(' ', '_'), today)
        os.makedirs(upload_path, exist_ok=True)
        
        # Сүрөттү сактоо
        filename = f'{timestamp}.jpg'
        filepath = os.path.join(upload_path, filename)
        
        # PIL менен сүрөттү сактоо
        img = Image.open(io.BytesIO(image_bytes))
        img.save(filepath, 'JPEG', quality=85)
        
        # Маалыматты attendance.json ге сактоо
        attendance = read_json(ATTENDANCE_FILE)
        attendance_record = {
            'id': len(attendance) + 1,
            'topic_id': int(topic_id),
            'topic_name': topic['name'],
            'department_id': topic['department_id'],
            'date': today,
            'time': datetime.now().strftime('%H:%M:%S'),
            'photo_path': f'/static/uploads/attendance/{dept_name}/{topic["name"].replace(" ", "_")}/{today}/{filename}',
            'teacher': session.get('username'),
            'captured_at': datetime.now().isoformat()
        }
        attendance.append(attendance_record)
        write_json(ATTENDANCE_FILE, attendance)
        
        return jsonify({
            'success': True, 
            'message': 'Сүрөт ийгиликтүү сакталды!',
            'photo_path': attendance_record['photo_path']
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/teacher/get_attendance/<int:topic_id>')
@login_required
def get_topic_attendance(topic_id):
    if session.get('user_role') != 'teacher':
        return jsonify({'error': 'Укук жок'}), 403
    
    attendance = read_json(ATTENDANCE_FILE)
    topic_attendance = [a for a in attendance if a['topic_id'] == topic_id]
    
    return jsonify(topic_attendance)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)