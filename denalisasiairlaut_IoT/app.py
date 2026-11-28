from flask import Flask, request, jsonify, render_template, send_from_directory, redirect, url_for, session
from functools import wraps
import hashlib
import json
import os
import time
import threading
import secrets
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import scoped_session, sessionmaker

app = Flask(__name__)

# ================================================================
# KONFIGURASI
# ================================================================
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    SECRET_KEY = secrets.token_hex(32)
    print("⚠️  PERINGATAN: SECRET_KEY tidak diset di environment variable.")
    print("   Menggunakan key acak sementara (akan berubah tiap restart server).")
    print("   Set env var SECRET_KEY untuk production!")
app.secret_key = SECRET_KEY

app.config['SESSION_COOKIE_SAMESITE'] = 'Strict'
app.config['SESSION_COOKIE_HTTPONLY'] = True

# ===== KONFIGURASI DATABASE =====
# Ganti sesuai konfigurasi MySQL Anda
# Format: mysql+pymysql://username:password@host/database
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///data.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
#app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
 #   'pool_recycle': 280,
  #  'pool_pre_ping': True,pyt
#}

# ===== INISIALISASI DATABASE =====
db = SQLAlchemy(app)

# ===== MODEL DATABASE =====
class SensorData(db.Model):
    __tablename__ = 'sensor_data'
    
    id = db.Column(db.Integer, primary_key=True)
    waktu = db.Column(db.DateTime, default=datetime.utcnow)
    suhu_air_laut = db.Column(db.Float, default=0)
    suhu_wadah = db.Column(db.Float, default=0)
    suhu_air_hasil = db.Column(db.Float, default=0)
    tds = db.Column(db.Float, default=0)
    ph = db.Column(db.Float, default=0)
    turbidity = db.Column(db.Float, default=0)
    berat_air_hasil = db.Column(db.Float, default=0)
    ketinggian = db.Column(db.Float, default=0)
    tegangan = db.Column(db.Float, default=0)
    arus = db.Column(db.Float, default=0)
    daya = db.Column(db.Float, default=0)
    dimmer_level = db.Column(db.Integer, default=0)
    lux = db.Column(db.Float, default=0)
    status_pompa1 = db.Column(db.Integer, default=0)
    status_pompa2 = db.Column(db.Integer, default=0)
    status_heater = db.Column(db.Integer, default=0)
    status_solenoid = db.Column(db.Integer, default=0)
    state = db.Column(db.Integer, default=0)

API_TOKEN = os.environ.get('API_TOKEN')
if not API_TOKEN:
    API_TOKEN = "change-this-token-in-production"
    print("⚠️  PERINGATAN: API_TOKEN tidak diset. Menggunakan token default yang TIDAK aman.")
    print("   Set env var API_TOKEN, lalu masukkan token yang sama di kode ESP32 (header X-API-Key).")

DATA_FILE = 'data/logs.json'
CONTROL_FILE = 'data/control.json'
MODE_FILE = 'data/mode.json'
USER_FILE = 'data/users.json'

os.makedirs('data', exist_ok=True)
os.makedirs('static/css', exist_ok=True)
os.makedirs('static/js', exist_ok=True)

esp_connected = False
last_heartbeat = 0

# ================================================================
# SETPOINT FILE
# ================================================================
SETPOINT_FILE = 'data/setpoints.json'

DEFAULT_SETPOINTS = {
    'suhu': 60,
    'tds': 500,
    'level': 2,
    'dimmer': 50,
    'lux_min': 100,      # Tambahan untuk kontrol pompa2
    'lux_max': 800       # Tambahan untuk kontrol pompa2
}

setpoint_lock = threading.Lock()

def load_setpoints():
    with setpoint_lock:
        try:
            with open(SETPOINT_FILE, 'r') as f:
                return json.load(f)
        except Exception:
            with open(SETPOINT_FILE, 'w') as f:
                json.dump(DEFAULT_SETPOINTS, f, indent=2)
            return DEFAULT_SETPOINTS.copy()

def save_setpoints_to_file(setpoints):
    write_json_safe(SETPOINT_FILE, setpoint_lock, setpoints)

data_lock = threading.Lock()
control_lock = threading.Lock()
mode_lock = threading.Lock()


# ================================================================
# HELPER: BACA/TULIS JSON DENGAN LOCK
# ================================================================
def read_json_safe(path, lock, default):
    with lock:
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except Exception:
            return default

def write_json_safe(path, lock, data):
    with lock:
        tmp_path = path + '.tmp'
        with open(tmp_path, 'w') as f:
            json.dump(data, f, indent=2)
        os.replace(tmp_path, path)


# ================================================================
# USER MANAGEMENT
# ================================================================
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def get_users():
    try:
        with open(USER_FILE, 'r') as f:
            return json.load(f)
    except Exception:
        default_users = {
            "admin": {
                "password": hash_password("admin123"),
                "name": "Administrator"
            }
        }
        with open(USER_FILE, 'w') as f:
            json.dump(default_users, f)
        return default_users


# ================================================================
# DECORATOR
# ================================================================
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'username' not in session:
            if request.path.startswith('/api/'):
                return jsonify({"status": "error", "message": "Belum login"}), 401
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('X-API-Key', '')
        if not secrets.compare_digest(token, API_TOKEN):
            return jsonify({"status": "error", "message": "Token tidak valid"}), 401
        return f(*args, **kwargs)
    return decorated


# ================================================================
# ROUTE UTAMA
# ================================================================
@app.route('/')
@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', username=session.get('name', 'User'))


# ================================================================
# ROUTE: LOGIN
# ================================================================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        data = request.json or {}
        username = data.get('username', '')
        password = data.get('password', '')
        users = get_users()
        if username in users:
            if users[username]['password'] == hash_password(password):
                session['username'] = username
                session['name'] = users[username]['name']
                return jsonify({"status": "success", "message": "Login berhasil!"})
        return jsonify({"status": "error", "message": "Username atau password salah!"}), 401
    return render_template('login.html')


# ================================================================
# ROUTE: LOGOUT
# ================================================================
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# ================================================================
# ROUTE: GET CURRENT USER
# ================================================================
@app.route('/api/user')
@login_required
def get_user():
    return jsonify({
        "username": session['username'],
        "name": session.get('name', 'User')
    })


# ================================================================
# ROUTE: TERIMA DATA DARI ESP32
# ================================================================
@app.route('/api/data', methods=['POST'])
@token_required
def receive_data():
    global esp_connected, last_heartbeat
    try:
        data = request.json
        data['timestamp'] = datetime.now().isoformat()
        data['time'] = datetime.now().strftime('%H:%M:%S')
        data['date'] = datetime.now().strftime('%Y-%m-%d')

        esp_connected = True
        last_heartbeat = time.time()

        # ===== SIMPAN KE FILE JSON =====
        logs = read_json_safe(DATA_FILE, data_lock, [])
        logs.append(data)
        if len(logs) > 1000:
            logs = logs[-1000:]
        write_json_safe(DATA_FILE, data_lock, logs)

        # ===== SIMPAN KE MySQL =====
        try:
            new_data = SensorData(
                suhu_air_laut=data.get('suhu_air_laut', 0),
                suhu_wadah=data.get('suhu_wadah', 0),
                suhu_air_hasil=data.get('suhu_air_hasil', 0),
                tds=data.get('tds', 0),
                ph=data.get('ph', 0),
                turbidity=data.get('turbidity', 0),
                berat_air_hasil=data.get('berat_air_hasil', 0),
                ketinggian=data.get('ketinggian', 0),
                tegangan=data.get('tegangan', 0),
                arus=data.get('arus', 0),
                daya=data.get('daya', 0),
                dimmer_level=data.get('dimmer_level', 0),
                lux=data.get('lux', 0),
                status_pompa1=data.get('status_pompa', 0),
                status_pompa2=data.get('status_pompa2', 0),
                status_heater=data.get('status_heater', 0),
                status_solenoid=data.get('status_solenoid', 0),
                state=data.get('state', 0)
            )
            db.session.add(new_data)
            db.session.commit()
            print("✅ Data tersimpan ke MySQL")
        except Exception as e:
            print(f"⚠️ Gagal simpan ke MySQL: {e}")
            db.session.rollback()

        return jsonify({"status": "success"}), 200
    except Exception as e:
        print(f"Error: {e}")
        return jsonify({"status": "error"}), 500


# ================================================================
# ROUTE: AMBIL DATA TERBARU
# ================================================================
@app.route('/api/latest')
@login_required
def get_latest():
    logs = read_json_safe(DATA_FILE, data_lock, [])
    if logs:
        data = logs[-1].copy()
        data['esp_connected'] = esp_connected
        return jsonify(data)
    return jsonify({"esp_connected": esp_connected})


# ================================================================
# ROUTE: AMBIL HISTORI (dari MySQL)
# ================================================================
@app.route('/api/history')
@login_required
def get_history():
    # Ambil dari MySQL, lebih lengkap
    data = SensorData.query.order_by(SensorData.waktu.desc()).limit(200).all()
    
    result = []
    for d in data:
        result.append({
            'time': d.waktu.strftime('%H:%M:%S'),
            'date': d.waktu.strftime('%Y-%m-%d'),
            'suhu_air_laut': d.suhu_air_laut,
            'suhu_wadah': d.suhu_wadah,
            'suhu_air_hasil': d.suhu_air_hasil,
            'tds': d.tds,
            'ph': d.ph,
            'turbidity': d.turbidity,
            'berat_air_hasil': d.berat_air_hasil,
            'ketinggian': d.ketinggian,
            'tegangan': d.tegangan,
            'arus': d.arus,
            'daya': d.daya,
            'dimmer_level': d.dimmer_level,
            'lux': d.lux,
            'status_pompa': d.status_pompa1,
            'status_pompa2': d.status_pompa2,
            'status_heater': d.status_heater,
            'status_solenoid': d.status_solenoid,
            'state': d.state
        })
    
    return jsonify(result)


# ================================================================
# ROUTE: KONTROL
# ================================================================
@app.route('/api/control', methods=['POST'])
@login_required
def control():
    try:
        data = request.json
        actuator = data.get('actuator')
        state = data.get('state')

        control_data = {
            'actuator': actuator,
            'state': state,
            'timestamp': datetime.now().isoformat()
        }
        write_json_safe(CONTROL_FILE, control_lock, control_data)

        print(f"📝 Perintah diterima: {actuator} → {state}")

        return jsonify({"status": "success", "command": control_data})
    except Exception as e:
        print(f"Error: {e}")
        return jsonify({"status": "error"}), 500


# ================================================================
# ROUTE: BACA PERINTAH (ESP32)
# ================================================================
@app.route('/api/control/read')
@token_required
def read_control():
    data = read_json_safe(CONTROL_FILE, control_lock, {})
    return jsonify(data)


@app.route('/api/control/done', methods=['POST'])
@token_required
def control_done():
    write_json_safe(CONTROL_FILE, control_lock, {})
    return jsonify({"status": "success"})

# ================================================================
# ROUTE: KONTROL POMPA 2 (BERDIRI SENDIRI, TIDAK TERIKAT MODE)
# ================================================================

POMPA2_FILE = 'data/pompa2.json'

# === Baca perintah pompa2 (dari dashboard) ===
@app.route('/api/control/pompa2', methods=['POST'])
@login_required
def control_pompa2():
    try:
        data = request.json
        state = data.get('state')
        
        # Validasi state
        if state not in [0, 1]:
            return jsonify({"status": "error", "message": "State harus 0 atau 1"}), 400
        
        write_json_safe(POMPA2_FILE, control_lock, {
            'state': state,
            'timestamp': datetime.now().isoformat()
        })
        
        print(f"📝 Pompa2 → {'ON' if state else 'OFF'}")
        return jsonify({"status": "success", "state": state})
    except Exception as e:
        print(f"Error: {e}")
        return jsonify({"status": "error"}), 500

# === Baca perintah pompa2 (untuk ESP32) ===
@app.route('/api/control/pompa2/read')
@token_required
def read_pompa2():
    data = read_json_safe(POMPA2_FILE, control_lock, {})
    return jsonify(data)

# === Hapus perintah pompa2 (setelah ESP32 eksekusi) ===
@app.route('/api/control/pompa2/done', methods=['POST'])
@token_required
def pompa2_done():
    write_json_safe(POMPA2_FILE, control_lock, {})
    return jsonify({"status": "success"})

# === Ambil status pompa2 untuk dashboard ===
@app.route('/api/pompa2/status')
@login_required
def get_pompa2_status():
    data = read_json_safe(POMPA2_FILE, control_lock, {})
    return jsonify({
        'status': data.get('state', 0),
        'timestamp': data.get('timestamp', '')
    })


# ================================================================
# ROUTE: MODE
# ================================================================
@app.route('/api/mode', methods=['GET', 'POST'])
def set_mode():
    if request.method == 'POST':
        if 'username' not in session:
            return jsonify({"status": "error", "message": "Belum login"}), 401
        try:
            data = request.json
            mode = data.get('mode', 'AUTO')
            write_json_safe(MODE_FILE, mode_lock, {"mode": mode})
            print(f"📌 Mode berubah: {mode}")
            return jsonify({"status": "success", "mode": mode})
        except Exception:
            return jsonify({"status": "error"}), 500
    else:
        if 'username' not in session:
            token = request.headers.get('X-API-Key', '')
            if not secrets.compare_digest(token, API_TOKEN):
                return jsonify({"status": "error", "message": "Token tidak valid"}), 401
        data = read_json_safe(MODE_FILE, mode_lock, {"mode": "AUTO"})
        return jsonify(data)


# ================================================================
# ROUTE: CLEAR HISTORY
# ================================================================
@app.route('/api/clear_history', methods=['POST'])
@login_required
def clear_history():
    write_json_safe(DATA_FILE, data_lock, [])
    # Hapus juga dari MySQL (opsional)
    try:
        db.session.query(SensorData).delete()
        db.session.commit()
        print("✅ Data di MySQL juga dihapus")
    except Exception as e:
        print(f"⚠️ Gagal hapus MySQL: {e}")
        db.session.rollback()
    return jsonify({"status": "success"})


# ================================================================
# ROUTE: EXPORT
# ================================================================
@app.route('/api/export')
@login_required
def export_data():
    logs = read_json_safe(DATA_FILE, data_lock, [])
    return jsonify(logs)


# ================================================================
# ROUTE: EXPORT DARI MYSQL (LEBIH LENGKAP)
# ================================================================
@app.route('/api/export_mysql')
@login_required
def export_mysql():
    data = SensorData.query.order_by(SensorData.waktu.desc()).all()
    result = []
    for d in data:
        result.append({
            'waktu': d.waktu.strftime('%Y-%m-%d %H:%M:%S'),
            'suhu_wadah': d.suhu_wadah,
            'tds': d.tds,
            'ph': d.ph,
            'lux': d.lux,
            'status_pompa1': d.status_pompa1,
            'status_pompa2': d.status_pompa2
        })
    return jsonify(result)


# ================================================================
# ROUTE: STATUS ESP
# ================================================================
@app.route('/api/status')
@login_required
def get_status():
    global esp_connected, last_heartbeat
    if time.time() - last_heartbeat > 30:
        esp_connected = False
    return jsonify({"connected": esp_connected})


# ================================================================
# ROUTE: SETPOINT
# ================================================================
@app.route('/api/setpoints', methods=['GET'])
@login_required
def get_setpoints():
    setpoints = load_setpoints()
    return jsonify(setpoints)

@app.route('/api/setpoint', methods=['POST'])
@login_required
def set_setpoint():
    try:
        data = request.json
        type_ = data.get('type')
        value = data.get('value')
        
        valid_types = ['suhu', 'tds', 'level', 'dimmer', 'lux_min', 'lux_max']
        if type_ not in valid_types:
            return jsonify({'status': 'error', 'message': 'Tipe tidak valid'}), 400
        
        if value is None or not isinstance(value, (int, float)):
            return jsonify({'status': 'error', 'message': 'Nilai tidak valid'}), 400
        
        ranges = {
            'suhu': (30, 80),
            'tds': (100, 1000),
            'level': (1, 8),
            'dimmer': (0, 100),
            'lux_min': (0, 2000),
            'lux_max': (0, 2000)
        }
        min_val, max_val = ranges.get(type_, (0, 100))
        if value < min_val or value > max_val:
            return jsonify({
                'status': 'error', 
                'message': f'Nilai harus antara {min_val} dan {max_val}'
            }), 400
        
        setpoints = load_setpoints()
        setpoints[type_] = value
        save_setpoints_to_file(setpoints)
        
        print(f"📌 Setpoint {type_} = {value}")
        
        return jsonify({
            'status': 'success',
            'message': f'Setpoint {type_} = {value}',
            'setpoints': setpoints
        })
    except Exception as e:
        print(f"❌ Error set setpoint: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/setpoint/<type>', methods=['GET'])
def get_setpoint_by_type(type_):
    if 'username' not in session:
        token = request.headers.get('X-API-Key', '')
        if not secrets.compare_digest(token, API_TOKEN):
            return jsonify({"status": "error", "message": "Token tidak valid"}), 401
    
    setpoints = load_setpoints()
    value = setpoints.get(type_)
    
    if value is None:
        return jsonify({'status': 'error', 'message': 'Tipe tidak ditemukan'}), 404
    
    return jsonify({'type': type_, 'value': value})

@app.route('/api/setpoints/all', methods=['GET'])
@token_required
def get_all_setpoints_esp():
    setpoints = load_setpoints()
    return jsonify(setpoints)


# ================================================================
# ROUTE: STATIC FILES
# ================================================================
@app.route('/static/css/<path:filename>')
def serve_css(filename):
    return send_from_directory('static/css', filename)

@app.route('/static/js/<path:filename>')
def serve_js(filename):
    return send_from_directory('static/js', filename)


# ================================================================
# CREATE DATABASE TABLES (jalankan sekali)
# ================================================================
def init_db():
    with app.app_context():
        db.create_all()
        print("✅ Database tables created!")


# ================================================================
# MAIN
# ================================================================
if __name__ == '__main__':
    # Buat tabel jika belum ada
    with app.app_context():
        db.create_all()
    
    print("=" * 60)
    print("🌊 DASHBOARD DESALINASI DENGAN MYSQL")
    print("=" * 60)
    print("📍 http://localhost:5000")
    print("📡 Menunggu data dari ESP32...")
    print("=" * 60)
    app.run(host='0.0.0.0', debug=False, port=5000)