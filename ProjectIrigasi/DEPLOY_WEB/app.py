from flask import Flask, render_template, jsonify, request, session, redirect, url_for
from flask_cors import CORS
from datetime import datetime
import time
import threading
import sqlite3
import json

app = Flask(__name__)
app.secret_key = 'irigasi_2026'
CORS(app)

DB_PATH = 'database.db'

# ========== DATA USER ==========
USERS = {
    'admin': 'admin123',
    'user': 'user123',
    'triyoga': 'irigasi123'
}

# ========== DATA SENSOR ==========
sensor_data = {
    'soil_moisture': 55,
    'tds': 650,
    'water_level': 75,
    # --- Sensor Greenhouse Baru ---
    'temperature': 28.0,
    'humidity': 65.0,
    'lux': 10000,
    # --- Pompa Existing ---
    'pompa_irigasi': False,
    'pompa_pengisian': False,
    'pompa_dosing': False,
    # --- Aktuator Baru ---
    'pompa_pestisida': False,
    'pompa_pengembunan': False,
    'kipas': False,
    'grow_light': False,
    # ---
    'target_tds': 800,
    'esp32_last_seen': None,
    'esp32_status': 'OFFLINE'
}

# ========== SETPOINT ==========
setpoints = {
    'target_tds_fertilizer': 1200,
    'target_tds_normal': 500,
    'soil_min': 40,
    'soil_max': 70,
    'water_min': 25,
    'water_max': 85,
    # --- Setpoint Greenhouse ---
    'temp_fan': 32,        # Suhu kipas ON
    'temp_mist': 35,       # Suhu pengembunan ON
    'target_lux': 10000    # Target lux grow light
}

# ========== DOSING DATA ==========
dosing_data = {
    'dosing_rate': 1.5,
    'total_dose_today': 0,
    'last_dose_time': None
}

# ========== MODE AKTUATOR ==========
modes = {
    'toren': 'auto',
    'irigasi': 'auto',
    'dosing': 'auto',
    'pestisida': 'auto',
    'pengembunan': 'auto',
    'growlight': 'auto'
}

# ========== JADWAL ==========
fertilizer_schedule = [1, 5]
pesticide_schedule = [1, 3]   # Senin, Rabu default
irrigation_schedules = [
    {'hour': 7, 'minute': 0, 'duration': 5, 'active': True},
    {'hour': 17, 'minute': 0, 'duration': 5, 'active': True}
]
pesticide_schedules = [
    {'hour': 8, 'minute': 0, 'duration': 5, 'active': True, 'day': 1},
    {'hour': 16, 'minute': 0, 'duration': 10, 'active': True, 'day': 3}
]
growlight_schedules = [
    {'hour': 18, 'minute': 0, 'duration': 360, 'active': True}  # 18:00 - 00:00 (6 jam)
]

irrigation_allowed_times = {
    'morning_start': 7.0,
    'morning_end': 9.0,
    'evening_start': 16.0,
    'evening_end': 18.0
}

# ========== DATABASE ==========
def init_database():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # ── Tabel existing (tidak berubah) ──
    cursor.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT, password TEXT)')
    cursor.execute('CREATE TABLE IF NOT EXISTS sensor_logs (id INTEGER PRIMARY KEY, timestamp TEXT, soil_moisture REAL, tds REAL, water_level REAL)')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # ── TAMBAHAN: Tabel log sensor greenhouse ──
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS greenhouse_logs (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            temperature  REAL,
            humidity     REAL,
            lux          REAL,
            kipas        INTEGER DEFAULT 0,
            pengembunan  INTEGER DEFAULT 0,
            grow_light   INTEGER DEFAULT 0,
            pestisida    INTEGER DEFAULT 0
        )
    ''')

    # ── TAMBAHAN: Tabel log aktuator (semua event ON/OFF) ──
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS actuator_logs (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            aktuator  TEXT,
            status    TEXT,
            mode      TEXT,
            source    TEXT DEFAULT 'auto'
        )
    ''')

    # ── Data default ──
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        cursor.executemany("INSERT INTO users (username, password) VALUES (?, ?)", [
            ('admin', 'admin123'), ('user', 'user123'), ('triyoga', 'irigasi123')
        ])
    cursor.execute("SELECT COUNT(*) FROM settings WHERE key = 'fertilizer_schedule'")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO settings (key, value) VALUES ('fertilizer_schedule', '[1,5]')")
    cursor.execute("SELECT COUNT(*) FROM settings WHERE key = 'pesticide_schedule'")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO settings (key, value) VALUES ('pesticide_schedule', '[1,3]')")
    conn.commit()
    conn.close()
    print("✅ Database ready")

# ========== HELPERS DB ==========
def save_setting(key, value):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)', (key, value))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"❌ Error save {key}: {e}")
        return False

def load_setting(key, default=None):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else default
    except:
        return default

def save_fertilizer_schedule(schedule):
    return save_setting('fertilizer_schedule', json.dumps(schedule))

def load_fertilizer_schedule_from_db():
    global fertilizer_schedule
    val = load_setting('fertilizer_schedule')
    fertilizer_schedule = json.loads(val) if val else [1, 5]
    print(f"✅ Jadwal pemupukan: {fertilizer_schedule}")

def save_pesticide_schedule(schedule):
    return save_setting('pesticide_schedule', json.dumps(schedule))

def load_pesticide_schedule_from_db():
    global pesticide_schedule
    val = load_setting('pesticide_schedule')
    pesticide_schedule = json.loads(val) if val else [1, 3]
    print(f"✅ Jadwal pestisida hari: {pesticide_schedule}")

def save_dosing_rate(rate):
    return save_setting('dosing_rate', str(rate))

def load_dosing_rate_from_db():
    global dosing_data
    val = load_setting('dosing_rate')
    dosing_data['dosing_rate'] = float(val) if val else 1.5
    print(f"✅ Dosing rate: {dosing_data['dosing_rate']} ml/detik")

def save_irrigation_schedules(schedules):
    save_setting('irrigation_schedules', json.dumps(schedules))

def load_irrigation_schedules_from_db():
    global irrigation_schedules
    val = load_setting('irrigation_schedules')
    if val:
        irrigation_schedules = json.loads(val)
        print(f"✅ Jadwal irigasi loaded")

def save_pesticide_schedules(schedules):
    save_setting('pesticide_schedules', json.dumps(schedules))

def load_pesticide_schedules_from_db():
    global pesticide_schedules
    val = load_setting('pesticide_schedules')
    if val:
        pesticide_schedules = json.loads(val)
        print(f"✅ Jadwal pestisida loaded")

def save_growlight_schedules(schedules):
    save_setting('growlight_schedules', json.dumps(schedules))

def load_growlight_schedules_from_db():
    global growlight_schedules
    val = load_setting('growlight_schedules')
    if val:
        growlight_schedules = json.loads(val)
        print(f"✅ Jadwal grow light loaded")

# ========== SENSOR LOG (existing, tidak berubah) ==========
def save_sensor_log(soil_moisture, tds, water_level, pump_toren, pump_irigasi, pump_dosing, mode_toren, mode_irigasi, mode_dosing):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO sensor_logs 
            (soil_moisture, tds, water_level, pump_toren, pump_irigasi, pump_dosing, mode_toren, mode_irigasi, mode_dosing)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (soil_moisture, tds, water_level, int(pump_toren), int(pump_irigasi), int(pump_dosing), mode_toren, mode_irigasi, mode_dosing))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"❌ Error save sensor log: {e}")

# ========== TAMBAHAN: GREENHOUSE LOG ==========
def save_greenhouse_log(temperature, humidity, lux, kipas, pengembunan, grow_light, pestisida):
    """Simpan data sensor greenhouse setiap interval ke database"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO greenhouse_logs
            (temperature, humidity, lux, kipas, pengembunan, grow_light, pestisida)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            temperature, humidity,
            lux if lux >= 0 else None,   # simpan NULL jika sensor gagal
            int(kipas), int(pengembunan),
            int(grow_light), int(pestisida)
        ))
        conn.commit()
        # Hapus data > 30 hari
        cursor.execute("DELETE FROM greenhouse_logs WHERE timestamp < datetime('now', '-30 days')")
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"❌ Error save greenhouse log: {e}")

# ========== TAMBAHAN: ACTUATOR LOG ==========
def save_actuator_log(aktuator, status, mode, source='auto'):
    """Simpan event setiap kali aktuator berubah status ON/OFF"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO actuator_logs (aktuator, status, mode, source)
            VALUES (?, ?, ?, ?)
        ''', (aktuator, status, mode, source))
        conn.commit()
        # Hapus data > 30 hari
        cursor.execute("DELETE FROM actuator_logs WHERE timestamp < datetime('now', '-30 days')")
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"❌ Error save actuator log: {e}")

# ========== SYSTEM LOG ==========
def add_system_log(level, message, source="system"):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS system_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                level TEXT, message TEXT, source TEXT
            )
        ''')
        cursor.execute("INSERT INTO system_logs (level, message, source) VALUES (?, ?, ?)", (level, message, source))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"❌ Error add system log: {e}")

# ========== DOSING LOG ==========
def save_dosing_log(target_dose, actual_dose, duration, status):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS dosing_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                target_dose_ml REAL, actual_dose_ml REAL,
                duration_seconds REAL, status TEXT
            )
        ''')
        cursor.execute('INSERT INTO dosing_logs (target_dose_ml, actual_dose_ml, duration_seconds, status) VALUES (?, ?, ?, ?)',
                       (target_dose, actual_dose, duration, status))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"❌ Error save dosing log: {e}")

# ========== HELPERS ==========
def get_current_day_type():
    today = datetime.now().weekday() + 1
    return 'pemupukan' if today in fertilizer_schedule else 'biasa'

def get_current_day_pesticide():
    today = datetime.now().weekday() + 1
    return 'pestisida' if today in pesticide_schedule else 'biasa'

def is_irrigation_allowed():
    now = datetime.now()
    current_time = now.hour + now.minute / 60.0
    return (7.0 <= current_time < 9.0) or (16.0 <= current_time < 18.0)

def is_daytime():
    now = datetime.now()
    h = now.hour
    return 6 <= h < 18

# ========== KONTROL OTOMATIS ==========
def kontrol_otomatis():
    while True:
        try:
            now = datetime.now()
            current_minute = now.hour * 60 + now.minute

            # --- JADWAL IRIGASI (existing, tidak diubah) ---
            for schedule in irrigation_schedules:
                if schedule.get('active', True):
                    schedule_minute = schedule['hour'] * 60 + schedule['minute']
                    if current_minute == schedule_minute:
                        if not sensor_data.get('jadwal_eksekusi', False):
                            sensor_data['pompa_irigasi'] = True
                            sensor_data['jadwal_eksekusi'] = True
                            print(f"📅 JADWAL: Pompa Irigasi ON jam {schedule['hour']:02d}:{schedule['minute']:02d}")
                            def matikan_jadwal():
                                sensor_data['pompa_irigasi'] = False
                                sensor_data['jadwal_eksekusi'] = False
                                print("📅 JADWAL: Pompa Irigasi OFF")
                            threading.Timer(schedule['duration'] * 60, matikan_jadwal).start()
                        break

            if sensor_data.get('jadwal_eksekusi', False):
                time.sleep(2)
                continue

            # --- AUTO IRIGASI (existing, tidak diubah) ---
            if modes['irigasi'] == 'auto':
                if is_irrigation_allowed():
                    if sensor_data['soil_moisture'] < setpoints['soil_min']:
                        sensor_data['pompa_irigasi'] = True
                    elif sensor_data['soil_moisture'] > setpoints['soil_max']:
                        sensor_data['pompa_irigasi'] = False
                else:
                    if sensor_data['pompa_irigasi']:
                        sensor_data['pompa_irigasi'] = False

            # --- AUTO DOSING (existing, tidak diubah) ---
            if modes['dosing'] == 'auto':
                if get_current_day_type() == 'pemupukan':
                    if sensor_data['pompa_irigasi'] and sensor_data['tds'] < sensor_data['target_tds']:
                        sensor_data['pompa_dosing'] = True
                    else:
                        sensor_data['pompa_dosing'] = False
                else:
                    sensor_data['pompa_dosing'] = False

            # --- JADWAL PESTISIDA ---
            for schedule in pesticide_schedules:
                if schedule.get('active', True):
                    schedule_day = schedule.get('day', 1)
                    schedule_minute = schedule['hour'] * 60 + schedule['minute']
                    if current_minute == schedule_minute and (datetime.now().weekday() + 1) == schedule_day:
                        if not sensor_data.get('pestisida_eksekusi', False):
                            sensor_data['pompa_pestisida'] = True
                            sensor_data['pestisida_eksekusi'] = True
                            print(f"🧪 JADWAL: Pompa Pestisida ON jam {schedule['hour']:02d}:{schedule['minute']:02d}")
                            def matikan_pestisida():
                                sensor_data['pompa_pestisida'] = False
                                sensor_data['pestisida_eksekusi'] = False
                                print("🧪 JADWAL: Pompa Pestisida OFF")
                            threading.Timer(schedule['duration'] * 60, matikan_pestisida).start()
                        break

            # --- AUTO KIPAS & PENGEMBUNAN ---
            if modes['pengembunan'] == 'auto':
                temp = sensor_data.get('temperature', 28)
                if temp >= setpoints['temp_mist']:
                    if not sensor_data['pompa_pengembunan']:
                        save_actuator_log('pengembunan', 'ON', 'auto')
                        print(f"💦 AUTO: Pengembunan ON ({temp}°C >= {setpoints['temp_mist']}°C)")
                    if not sensor_data['kipas']:
                        save_actuator_log('kipas', 'ON', 'auto')
                        print(f"🌀 AUTO: Kipas ON (suhu mist)")
                    sensor_data['pompa_pengembunan'] = True
                    sensor_data['kipas'] = True
                elif temp >= setpoints['temp_fan']:
                    if sensor_data['pompa_pengembunan']:
                        save_actuator_log('pengembunan', 'OFF', 'auto')
                    if not sensor_data['kipas']:
                        save_actuator_log('kipas', 'ON', 'auto')
                        print(f"🌀 AUTO: Kipas ON ({temp}°C >= {setpoints['temp_fan']}°C)")
                    sensor_data['pompa_pengembunan'] = False
                    sensor_data['kipas'] = True
                else:
                    if sensor_data['pompa_pengembunan']:
                        save_actuator_log('pengembunan', 'OFF', 'auto')
                    if sensor_data['kipas']:
                        save_actuator_log('kipas', 'OFF', 'auto')
                        print(f"🌀 AUTO: Kipas OFF (suhu normal)")
                    sensor_data['pompa_pengembunan'] = False
                    sensor_data['kipas'] = False

            # --- AUTO GROW LIGHT ---
            if modes['growlight'] == 'auto':
                lux = sensor_data.get('lux', 10000)
                target = setpoints.get('target_lux', 10000)

                # Cek jadwal grow light (malam hari)
                growlight_by_schedule = False
                for sch in growlight_schedules:
                    if sch.get('active', True):
                        sch_minute = sch['hour'] * 60 + sch['minute']
                        duration  = sch.get('duration', 360)
                        end_minute = sch_minute + duration

                        if end_minute < 1440:
                            # Jadwal tidak melewati tengah malam
                            if sch_minute <= current_minute < end_minute:
                                growlight_by_schedule = True
                                break
                        else:
                            # Jadwal melewati tengah malam (misal 18:00 + 360 = 00:00)
                            # Aktif dari sch_minute s.d. 23:59 ATAU dari 00:00 s.d. (end_minute-1440)
                            if current_minute >= sch_minute or current_minute < (end_minute - 1440):
                                growlight_by_schedule = True
                                break

                if growlight_by_schedule:
                    if not sensor_data['grow_light']:
                        print(f"💡 AUTO: Grow Light ON (jadwal malam, menit={current_minute})")
                        save_actuator_log('grow_light', 'ON', 'auto')
                    sensor_data['grow_light'] = True
                elif not is_daytime():
                    if sensor_data['grow_light']:
                        print(f"💡 AUTO: Grow Light OFF (malam, tidak ada jadwal aktif)")
                        save_actuator_log('grow_light', 'OFF', 'auto')
                    sensor_data['grow_light'] = False
                elif lux >= 0 and lux < target:
                    if not sensor_data['grow_light']:
                        print(f"💡 AUTO: Grow Light ON (siang, lux={lux} < target={target})")
                        save_actuator_log('grow_light', 'ON', 'auto')
                    sensor_data['grow_light'] = True
                else:
                    if sensor_data['grow_light']:
                        print(f"💡 AUTO: Grow Light OFF (siang, lux={lux} >= target={target})")
                        save_actuator_log('grow_light', 'OFF', 'auto')
                    sensor_data['grow_light'] = False

        except Exception as e:
            print(f"Error kontrol_otomatis: {e}")
        time.sleep(2)

# ========== THREAD STATUS ESP32 ==========
def cek_status_esp32():
    while True:
        if sensor_data['esp32_last_seen']:
            selisih = (datetime.now() - sensor_data['esp32_last_seen']).total_seconds()
            sensor_data['esp32_status'] = 'ONLINE' if selisih < 15 else 'OFFLINE'
        else:
            sensor_data['esp32_status'] = 'OFFLINE'
        time.sleep(5)

# ========== ROUTES ==========
@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login')
def login():
    return render_template('login.html')

@app.route('/auth/login', methods=['POST'])
def auth_login():
    data = request.json
    if data.get('username') in USERS and USERS[data.get('username')] == data.get('password'):
        session['logged_in'] = True
        session['username'] = data.get('username')
        return jsonify({'status': 'success', 'redirect': '/dashboard'})
    return jsonify({'status': 'error', 'message': 'Login gagal!'})

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
def dashboard():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    return render_template('dashboard.html')

@app.route('/api/sensors', methods=['GET'])
def get_sensors():
    data = sensor_data.copy()
    data['mode_toren'] = modes['toren']
    data['mode_irigasi'] = modes['irigasi']
    data['mode_dosing'] = modes['dosing']
    data['mode_pestisida'] = modes['pestisida']
    data['mode_pengembunan'] = modes['pengembunan']
    data['mode_growlight'] = modes['growlight']
    data['username'] = session.get('username')
    data['day_type'] = get_current_day_type()
    data['day_type_pesticide'] = get_current_day_pesticide()
    data['esp32_status'] = sensor_data.get('esp32_status', 'OFFLINE')
    data['fertilizer_schedule'] = fertilizer_schedule
    data['pesticide_schedule'] = pesticide_schedule
    data['irrigation_schedules'] = irrigation_schedules
    data['pesticide_schedules'] = pesticide_schedules
    data['growlight_schedules'] = growlight_schedules
    data['soil_min'] = setpoints['soil_min']
    data['soil_max'] = setpoints['soil_max']
    data['temp_fan'] = setpoints['temp_fan']
    data['temp_mist'] = setpoints['temp_mist']
    data['target_lux'] = setpoints['target_lux']
    data['dosing_rate'] = dosing_data['dosing_rate']
    data['total_dose_today'] = dosing_data['total_dose_today']

    def fmt_jam(t):
        jam = int(t)
        menit = int((t - jam) * 60)
        return f"{jam:02d}:{menit:02d}"

    data['irrigation_allowed_times'] = f"🌅 Pagi: {fmt_jam(irrigation_allowed_times['morning_start'])} - {fmt_jam(irrigation_allowed_times['morning_end'])} | 🌇 Sore: {fmt_jam(irrigation_allowed_times['evening_start'])} - {fmt_jam(irrigation_allowed_times['evening_end'])}"
    return jsonify(data)

@app.route('/api/esp32/data', methods=['POST'])
def esp32_communication():
    global sensor_data
    data = request.get_json()
    if data:
        sensor_data['esp32_last_seen'] = datetime.now()
        sensor_data['soil_moisture'] = data.get('soil_moisture', sensor_data['soil_moisture'])
        sensor_data['tds'] = data.get('tds', sensor_data['tds'])
        sensor_data['water_level'] = data.get('water_level', sensor_data['water_level'])
        # --- Sensor Greenhouse ---
        sensor_data['temperature'] = data.get('temperature', sensor_data['temperature'])
        sensor_data['humidity'] = data.get('humidity', sensor_data['humidity'])
        # Lux hanya diupdate jika ESP32 mengirim field 'lux' (sensor valid)
        # Jika field tidak ada (sensor BH1750 gagal), pertahankan nilai lux sebelumnya
        if 'lux' in data:
            sensor_data['lux'] = data['lux']

        save_sensor_log(
            sensor_data['soil_moisture'], sensor_data['tds'], sensor_data['water_level'],
            sensor_data['pompa_pengisian'], sensor_data['pompa_irigasi'], sensor_data['pompa_dosing'],
            modes['toren'], modes['irigasi'], modes['dosing']
        )

        # ── TAMBAHAN: simpan log greenhouse setiap data masuk dari ESP32 ──
        save_greenhouse_log(
            sensor_data['temperature'],
            sensor_data['humidity'],
            sensor_data['lux'],
            sensor_data['kipas'],
            sensor_data['pompa_pengembunan'],
            sensor_data['grow_light'],
            sensor_data['pompa_pestisida']
        )

        if modes['toren'] == 'auto':
            sensor_data['pompa_pengisian'] = data.get('pompa_pengisian', sensor_data['pompa_pengisian'])

        sensor_data['target_tds'] = setpoints['target_tds_fertilizer'] if get_current_day_type() == 'pemupukan' else setpoints['target_tds_normal']

        response = {
            'mode_toren': modes['toren'],
            'mode_irigasi': modes['irigasi'],
            'mode_dosing': modes['dosing'],
            'mode_pestisida': modes['pestisida'],
            'mode_pengembunan': modes['pengembunan'],
            'mode_growlight': modes['growlight'],
            'soil_min': setpoints['soil_min'],
            'soil_max': setpoints['soil_max'],
            'water_min': setpoints['water_min'],
            'water_max': setpoints['water_max'],
            'temp_fan': setpoints['temp_fan'],
            'temp_mist': setpoints['temp_mist'],
            'target_lux': setpoints['target_lux'],
            'target_tds': sensor_data['target_tds'],
            'dosing_rate': dosing_data['dosing_rate'],
            'pump_toren': 'on' if sensor_data['pompa_pengisian'] else 'off',
            'pump_irigasi': 'on' if sensor_data['pompa_irigasi'] else 'off',
            'pump_dosing': 'on' if sensor_data['pompa_dosing'] else 'off',
            'pump_pestisida': 'on' if sensor_data['pompa_pestisida'] else 'off',
            'pump_pengembunan': 'on' if sensor_data['pompa_pengembunan'] else 'off',
            'kipas': 'on' if sensor_data['kipas'] else 'off',
            'grow_light': 'on' if sensor_data['grow_light'] else 'off'
        }
        return jsonify(response)
    return jsonify({'status': 'error'})

@app.route('/api/mode', methods=['POST'])
def update_mode():
    data = request.json
    pump = data.get('pump')
    mode = data.get('mode')
    if pump in modes:
        modes[pump] = mode
        print(f"⚙️ Mode {pump} diubah ke {mode}")
    return jsonify({'status': 'ok'})

@app.route('/api/control/<pump>/<action>')
def manual_control(pump, action):
    if 'logged_in' not in session or not session['logged_in']:
        return jsonify({'error': 'Unauthorized'}), 401

    pump_map = {
        'toren': ('pompa_pengisian', 'toren'),
        'irigasi': ('pompa_irigasi', 'irigasi'),
        'dosing': ('pompa_dosing', 'dosing'),
        'pestisida': ('pompa_pestisida', 'pestisida'),
        'pengembunan': ('pompa_pengembunan', 'pengembunan'),
        'kipas': ('kipas', 'pengembunan'),
        'growlight': ('grow_light', 'growlight')
    }

    if pump not in pump_map:
        return jsonify({'status': 'error', 'message': 'Pompa tidak dikenali'})

    sensor_key, mode_key = pump_map[pump]
    if modes.get(mode_key) != 'manual':
        return jsonify({'status': 'error', 'message': 'Mode AUTO, ganti ke MANUAL dulu'})

    sensor_data[sensor_key] = (action == 'on')
    print(f"🔥 MANUAL: {pump.upper()} {action.upper()}")

    # ── TAMBAHAN: simpan log event manual ──
    save_actuator_log(pump, action.upper(), 'manual', session.get('username', 'user'))

    return jsonify({
        'status': 'ok',
        'pump_toren': 'on' if sensor_data['pompa_pengisian'] else 'off',
        'pump_irigasi': 'on' if sensor_data['pompa_irigasi'] else 'off',
        'pump_dosing': 'on' if sensor_data['pompa_dosing'] else 'off',
        'pump_pestisida': 'on' if sensor_data['pompa_pestisida'] else 'off',
        'pump_pengembunan': 'on' if sensor_data['pompa_pengembunan'] else 'off',
        'kipas': 'on' if sensor_data['kipas'] else 'off',
        'grow_light': 'on' if sensor_data['grow_light'] else 'off'
    })

@app.route('/api/logs/greenhouse', methods=['GET'])
def get_greenhouse_logs():
    """Ambil 100 data terakhir log sensor greenhouse"""
    if not session.get('logged_in'):
        return jsonify({'error': 'Unauthorized'}), 401
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT timestamp, temperature, humidity, lux,
                   kipas, pengembunan, grow_light, pestisida
            FROM greenhouse_logs
            ORDER BY timestamp DESC
            LIMIT 100
        ''')
        rows = cursor.fetchall()
        conn.close()
        data = []
        for r in rows:
            data.append({
                'timestamp':   r[0],
                'temperature': r[1],
                'humidity':    r[2],
                'lux':         r[3],
                'kipas':       bool(r[4]),
                'pengembunan': bool(r[5]),
                'grow_light':  bool(r[6]),
                'pestisida':   bool(r[7])
            })
        return jsonify(data)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/logs/actuator', methods=['GET'])
def get_actuator_logs():
    """Ambil 100 event aktuator terakhir"""
    if not session.get('logged_in'):
        return jsonify({'error': 'Unauthorized'}), 401
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT timestamp, aktuator, status, mode, source
            FROM actuator_logs
            ORDER BY timestamp DESC
            LIMIT 100
        ''')
        rows = cursor.fetchall()
        conn.close()
        data = []
        for r in rows:
            data.append({
                'timestamp': r[0],
                'aktuator':  r[1],
                'status':    r[2],
                'mode':      r[3],
                'source':    r[4]
            })
        return jsonify(data)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/setpoints', methods=['POST'])
def update_setpoints():
    data = request.json
    for key, value in data.items():
        if key in setpoints:
            setpoints[key] = value
    return jsonify({'status': 'ok'})

@app.route('/api/schedules/fertilizer', methods=['POST'])
def update_fertilizer_schedule():
    global fertilizer_schedule
    if 'logged_in' not in session or not session['logged_in']:
        return jsonify({'error': 'Unauthorized'}), 401
    fertilizer_schedule = request.json
    save_fertilizer_schedule(fertilizer_schedule)
    return jsonify({'status': 'ok'})

@app.route('/api/schedules/pesticide_days', methods=['POST'])
def update_pesticide_schedule():
    global pesticide_schedule
    if 'logged_in' not in session or not session['logged_in']:
        return jsonify({'error': 'Unauthorized'}), 401
    pesticide_schedule = request.json
    save_pesticide_schedule(pesticide_schedule)
    return jsonify({'status': 'ok'})

@app.route('/api/schedules/irrigation', methods=['POST'])
def update_irrigation_schedule():
    global irrigation_schedules
    if 'logged_in' not in session or not session['logged_in']:
        return jsonify({'error': 'Unauthorized'}), 401
    irrigation_schedules = request.json
    save_irrigation_schedules(irrigation_schedules)
    return jsonify({'status': 'ok'})

@app.route('/api/schedules/pesticide', methods=['POST'])
def update_pesticide_schedules():
    global pesticide_schedules
    if 'logged_in' not in session or not session['logged_in']:
        return jsonify({'error': 'Unauthorized'}), 401
    pesticide_schedules = request.json
    save_pesticide_schedules(pesticide_schedules)
    return jsonify({'status': 'ok'})

@app.route('/api/schedules/growlight', methods=['POST'])
def update_growlight_schedules():
    global growlight_schedules
    if 'logged_in' not in session or not session['logged_in']:
        return jsonify({'error': 'Unauthorized'}), 401
    growlight_schedules = request.json
    save_growlight_schedules(growlight_schedules)
    return jsonify({'status': 'ok'})

@app.route('/api/dosing/calibrate', methods=['POST'])
def calibrate_dosing():
    global dosing_data
    if 'logged_in' not in session or not session['logged_in']:
        return jsonify({'error': 'Unauthorized'}), 401
    data = request.json
    rate = float(data.get('rate', 1.5))
    dosing_data['dosing_rate'] = rate
    save_dosing_rate(rate)
    return jsonify({'status': 'ok', 'rate': dosing_data['dosing_rate']})

@app.route('/api/dosing/start', methods=['POST'])
def start_dosing():
    if 'logged_in' not in session or not session['logged_in']:
        return jsonify({'error': 'Unauthorized'}), 401
    data = request.json
    target_dose = data.get('dose', 100)
    if modes.get('dosing') == 'manual':
        sensor_data['pompa_dosing'] = True
        sensor_data['is_dosing_active'] = True
        sensor_data['current_dose_ml'] = 0
        sensor_data['target_dose_ml'] = target_dose
        add_system_log('INFO', f'Dosing dimulai manual: target {target_dose} ml', session.get('username'))
        return jsonify({'status': 'ok', 'target_dose': target_dose, 'pump_dosing': 'on'})
    return jsonify({'status': 'error', 'message': 'Mode AUTO, ganti ke MANUAL dulu'})

@app.route('/api/dosing/stop', methods=['POST'])
def stop_dosing():
    if 'logged_in' not in session or not session['logged_in']:
        return jsonify({'error': 'Unauthorized'}), 401
    sensor_data['pompa_dosing'] = False
    if sensor_data.get('is_dosing_active'):
        sensor_data['is_dosing_active'] = False
        if sensor_data.get('current_dose_ml', 0) > 0:
            save_dosing_log(sensor_data.get('target_dose_ml', 0), sensor_data.get('current_dose_ml', 0), 0, 'stopped_manual')
    add_system_log('INFO', f"Dosing dihentikan manual ({sensor_data.get('current_dose_ml', 0):.0f} ml tersalurkan)", session.get('username'))
    sensor_data['current_dose_ml'] = 0
    return jsonify({'status': 'ok', 'pump_dosing': 'off'})

# ========== MAIN ==========
if __name__ == '__main__':
    init_database()
    load_fertilizer_schedule_from_db()
    load_pesticide_schedule_from_db()
    load_dosing_rate_from_db()
    load_irrigation_schedules_from_db()
    load_pesticide_schedules_from_db()
    load_growlight_schedules_from_db()
    threading.Thread(target=kontrol_otomatis, daemon=True).start()
    threading.Thread(target=cek_status_esp32, daemon=True).start()

    print("\n" + "="*50)
    print("🌱 SMART DRIP IRRIGATION + GREENHOUSE SYSTEM")
    print("="*50)
    print("📡 http://localhost:5000")
    print("📝 Login: admin / admin123")
    print("="*50 + "\n")

    app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)