"""KALARRA Vision Control - multi-camera Flask controller (max 8)."""
import copy
import io
import json
import re
import threading
import time
import socket
from queue import Queue
from datetime import datetime
from pathlib import Path
import cv2
from flask import Flask, jsonify, render_template, request, send_file
from flask_sock import Sock
from camera_backend import HikCamera, SDK_ERROR, discover
from inspection.yolo11_detector import YOLO11Detector
from inspection.crop_manager_v383 import crop_expand

BASE = Path(__file__).resolve().parent
DB = BASE / 'data' / 'config.json'
CAPTURE_DB = BASE / 'data' / 'capture_config.json'
MVS_IMAGE_KEYS = ('exposure', 'auto_exposure', 'gain', 'auto_gain', 'gamma', 'gamma_enabled')
DEFAULTS = dict(trigger_mode='software', interval=3.000, trigger_line='Line0', trigger_edge='RisingEdge',
                exposure=20000.0, auto_exposure=False, gain=0.0, auto_gain=False,
                gamma=1.0, gamma_enabled=False, rotation=0, save_enabled=True,
                save_mode='auto', save_folder=str(BASE / 'captures'), image_format='jpg', prefix='capture')
COMM_DEFAULTS = dict(ip='0.0.0.0', port=9000, listen_timer_ms=100)
CAPTURE_DEFAULTS = dict(roi={'x':0,'y':0,'w':0,'h':0}, expand_horizontal=0, expand_vertical=0, noread_delay_ms=100, output_folder=str(BASE/'captures'/'detection'))
app = Flask(__name__)
sock = Sock(app)
mutex = threading.RLock()


def load_db():
    try:
        obj = json.loads(DB.read_text(encoding='utf-8'))
        if isinstance(obj, dict) and isinstance(obj.get('cameras'), list):
            obj['cameras'] = obj['cameras'][:8]
            for cam in obj['cameras']:
                cam['settings'] = {**DEFAULTS, **cam.get('settings', {})}
            return obj
    except (OSError, ValueError, TypeError):
        pass
    return {'cameras': [], 'selected': None}


db = load_db()
sessions = {}
logs = []
code_queue = Queue(maxsize=1000)
tcp_service = None
# TCP monitoring state
TCP_MONITOR = {'client_connected': False, 'client_ip': '', 'client_port': 0, 'rx_count': 0, 'last_data': '', 'last_time': ''}
tcp_rx_log = []
def load_capture_config():
    cfg = {**COMM_DEFAULTS, **CAPTURE_DEFAULTS}
    try:
        if CAPTURE_DB.exists():
            saved = json.loads(CAPTURE_DB.read_text(encoding='utf-8'))
            if isinstance(saved, dict):
                cfg.update(saved)
                if 'roi' not in cfg or not isinstance(cfg['roi'], dict):
                    cfg['roi'] = CAPTURE_DEFAULTS['roi'].copy()
    except Exception:
        pass
    return cfg


def save_capture_config():
    CAPTURE_DB.parent.mkdir(parents=True, exist_ok=True)
    tmp = CAPTURE_DB.with_suffix('.tmp')
    tmp.write_text(json.dumps(capture_config, indent=2, ensure_ascii=False), encoding='utf-8')
    tmp.replace(CAPTURE_DB)


capture_config = load_capture_config()

# YOLO11 production detector (Label class)

# ============================================
# KALARRA VISION - YOLO MODEL SELECTION
# ============================================

YOLO_MODELS = {
    "lama": r"C:\projectgresik\model\best.pt",
    "baru": r"C:\projectgresik\model\best_baru.pt"
}
try:
    YOLO_SELECTION_FILE = BASE / "data" / "yolo_model_selection.json"
    saved_model = json.loads(YOLO_SELECTION_FILE.read_text(encoding="utf-8")).get("model", "lama")
    active_yolo_model = saved_model if saved_model in YOLO_MODELS else "lama"
except (OSError, ValueError, TypeError, AttributeError):
    active_yolo_model = "lama"


yolo_detector = YOLO11Detector(
    model_path=YOLO_MODELS[active_yolo_model],
    confidence=0.5,
    target_class="Label"
)


# Production inspection trigger layer
inspection_state = {
    'running': False,
    'current_code': '',
    'last_file': '',
    'last_status': 'WAITING TCP CODE',
    'processed': 0
}

def inspection_status_update(**kwargs):
    with mutex:
        inspection_state.update(kwargs)

def inspection_worker():
    """Production inspection: only runs after TCP FIFO trigger."""
    while True:
        
        try:
            with mutex:
                job = code_queue.get_nowait() if not code_queue.empty() else None
                if job is not None:
                    inspection_state['running'] = True

            if job is None:
                time.sleep(0.02)
                continue

            code = str(job.get('code','')).strip()
            rx_time = job.get('timestamp', datetime.now())
            inspection_status_update(current_code=code, last_status='TRIGGER RECEIVED', running=True)


            serial = db.get('selected')
            if not serial:
                inspection_status_update(last_status='NO CAMERA SELECTED', running=False)
                continue

            if code.lower() == 'noread':
                time.sleep(max(0, int(capture_config.get('noread_delay_ms',100)))/1000.0)

            deadline=time.time()+10
            saved=False

            while time.time() < deadline:
                with mutex:
                    sess=sessions.get(serial)
                    frame=sess.frame.copy() if sess and sess.frame is not None else None

                if frame is None:
                    time.sleep(0.05)
                    continue

                det=yolo_detector.detect(frame)

                if det.get('found'):
                    roi=capture_config.get('roi',{})
                    inside=False
                    if int(roi.get('w',0))>0 and int(roi.get('h',0))>0:
                        inside=(int(roi['x']) <= det['cx'] <= int(roi['x'])+int(roi['w'])
                                and int(roi['y']) <= det['cy'] <= int(roi['y'])+int(roi['h']))

                    status='OK' if inside else 'NG'

                    # Crop only detected Label object, not full frame
                    crop = crop_expand(
                        frame,
                        det,
                        int(capture_config.get('expand_horizontal', 0)),
                        int(capture_config.get('expand_vertical', 0))
                    )

                    if crop is None or crop.size == 0:
                        inspection_status_update(last_status='NG EMPTY CROP')
                        break

                    filename=save_detection_image(crop, code, rx_time)

                    # save debug image with bbox and centroid
                    try:
                        debug = frame.copy()
                        cv2.rectangle(debug,(det['x1'],det['y1']),(det['x2'],det['y2']),(0,255,0),3)
                        cv2.circle(debug,(det['cx'],det['cy']),8,(0,0,255),-1)
                        cv2.putText(debug,f"Label {det['confidence']:.2f}",(det['x1'],max(20,det['y1']-10)),
                                    cv2.FONT_HERSHEY_SIMPLEX,0.8,(0,255,0),2)
                        save_debug_image(debug, code, rx_time)
                    except Exception:
                        pass

                    inspection_status_update(last_file=filename,last_status=f'{status} YOLO Label {det["confidence"]:.2f}')
                    saved=True
                    break

                if code.lower()=='noread':
                    filename=save_detection_image(frame, code, rx_time)
                    inspection_status_update(last_file=filename,last_status='NG NoRead')
                    saved=True
                    break

                time.sleep(0.05)

            if not saved:
                inspection_status_update(last_status='NG LABEL TIMEOUT')

            inspection_status_update(processed=inspection_state['processed']+1, running=False)
  
        except Exception as exc:
            import traceback
            traceback.print_exc()
            event('MVS read failed: ' + str(exc), 'ERROR')
            return fail('Gagal membaca MVS UserSet1: ' + str(exc))



def tcp_update(data='', addr=None, connected=None):
    with mutex:
        if connected is not None:
            TCP_MONITOR['client_connected'] = connected
        if addr:
            TCP_MONITOR['client_ip'] = str(addr[0])
            TCP_MONITOR['client_port'] = int(addr[1])
        if data:
            TCP_MONITOR['rx_count'] += 1
            TCP_MONITOR['last_data'] = data
            TCP_MONITOR['last_time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
            tcp_rx_log.insert(0, {'time': TCP_MONITOR['last_time'], 'data': data})
            del tcp_rx_log[100:]


class TCPServerService:
    def __init__(self):
        self.stop = threading.Event()
        self.thread = None
    def start(self):
        if self.thread and self.thread.is_alive(): return
        self.stop.clear()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()
    def run(self):
        while not self.stop.is_set():
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
                    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    srv.bind((capture_config['ip'], int(capture_config['port'])))
                    srv.listen(1)
                    srv.settimeout(1)
                    event('TCP Server listening')
                    while not self.stop.is_set():
                        try:
                            client, addr = srv.accept()
                        except socket.timeout:
                            continue
                        tcp_update(addr=addr, connected=True)
                        with client:
                            while not self.stop.is_set():
                                try:
                                    data = client.recv(1024)
                                except socket.timeout:
                                    continue
                                if not data:
                                    break
                                for code in data.decode(errors='ignore').replace('\r','\n').split('\n'):
                                    code=code.strip()
                                    if code:
                                        tcp_update(data=code)
                                        try:
                                            code_queue.put_nowait({'code':code,'timestamp':datetime.now()})
                                        except Exception:
                                            event('CODE FIFO penuh','ERROR')
                            
                            tcp_update(connected=False)
            except Exception as exc:
                event('TCP Server error: '+str(exc),'ERROR')
                time.sleep(2)


def persist():
    DB.parent.mkdir(parents=True, exist_ok=True)
    tmp = DB.with_suffix('.tmp')
    tmp.write_text(json.dumps(db, indent=2, ensure_ascii=False), encoding='utf-8')
    tmp.replace(DB)


def event(msg, level='INFO'):
    with mutex:
        logs.insert(0, {'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'level': level, 'message': msg})
        del logs[200:]


def fail(msg, status=400):
    return jsonify(ok=False, error=str(msg)), status


def find_cam(serial):
    return next((c for c in db['cameras'] if c['serial'] == serial), None)


def settings_valid(raw):
    s = {**DEFAULTS, **raw}
    if s['trigger_mode'] not in ('software', 'hardware'): raise ValueError('Trigger mode tidak valid')
    interval = str(s['interval']).strip()
    if not re.fullmatch(r'\d+(?:\.\d{1,3})?', interval):
        raise ValueError('Interval harus angka detik dengan maksimal 3 desimal, contoh 0.125')
    s['interval'] = float(interval)
    if not .001 <= s['interval'] <= 3600: raise ValueError('Interval harus 0.001–3600 detik')
    if s['trigger_line'] not in ('Line0', 'Line1', 'Line2', 'Line3'): raise ValueError('Trigger line tidak valid')
    if s['trigger_edge'] not in ('RisingEdge', 'FallingEdge'): raise ValueError('Trigger edge tidak valid')
    for k in ('exposure', 'gain', 'gamma'): s[k] = float(s[k])
    if not 1 <= s['exposure'] <= 10000000: raise ValueError('Exposure di luar rentang aplikasi')
    if not 0 <= s['gain'] <= 100: raise ValueError('Gain di luar rentang aplikasi')
    if not .1 <= s['gamma'] <= 4: raise ValueError('Gamma di luar rentang aplikasi')
    s['rotation'] = int(s['rotation'])
    if s['rotation'] not in (0, 90, 180, 270): raise ValueError('Rotation tidak valid')
    if s['image_format'] not in ('jpg', 'png', 'bmp'): raise ValueError('Image format tidak valid')
    if s['save_mode'] not in ('auto', 'manual'): raise ValueError('Save mode tidak valid')
    for k in ('auto_exposure', 'auto_gain', 'gamma_enabled', 'save_enabled'):
        if not isinstance(s[k], bool): raise ValueError(k + ' harus boolean')
    s['save_folder'] = str(s['save_folder']).strip()
    if not s['save_folder']: raise ValueError('Folder tidak boleh kosong')
    s['prefix'] = str(s['prefix']).strip()
    if not s['prefix'] or len(s['prefix']) > 50 or any(ch in s['prefix'] for ch in '\\/:*?"<>|'):
        raise ValueError('Prefix file tidak valid')
    return s


def save_image(frame, s, serial):
    folder = Path(s['save_folder']).expanduser() / re.sub(r'[^a-zA-Z0-9_-]', '_', serial)
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{s['prefix']}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.{s['image_format']}"
    dest = folder / filename
    if not cv2.imwrite(str(dest), frame): raise RuntimeError('Gagal menyimpan gambar: ' + str(dest))
    return str(dest)


def rotate(frame, angle):
    if angle == 90: return cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
    if angle == 180: return cv2.rotate(frame, cv2.ROTATE_180)
    if angle == 270: return cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return frame


class Session:
    def __init__(self, serial):
        self.serial = serial
        self.stop = threading.Event()
        self.thread = None
        self.running = False
        self.busy = False
        self.count = 0
        self.error = ''
        self.last_capture = None
        self.last_filename = ''
        self.resolution = ''
        self.preview = None
        self.preview_seq = 0
        self.frame = None

    def public(self):
        return dict(running=self.running, busy=self.busy, count=self.count, error=self.error,
                    last_capture=self.last_capture, last_filename=self.last_filename,
                    resolution=self.resolution, has_preview=self.preview is not None)

    def start(self, settings):
        if self.busy or self.running or (self.thread and self.thread.is_alive()):
            raise ValueError('Kamera sudah berjalan')
        self.stop.clear()
        self.busy, self.running, self.count, self.error = True, False, 0, ''
        self.preview, self.frame = None, None
        self.thread = threading.Thread(target=self._run, args=(copy.deepcopy(settings),), daemon=True)
        self.thread.start()

    def _run(self, settings):
        cam = HikCamera(self.serial)
        try:
            cam.open(settings)
            with mutex: self.running, self.busy = True, False
            event('Camera START: ' + self.serial)
            next_due = time.monotonic()
            while not self.stop.is_set():
                if settings['trigger_mode'] == 'software':
                    delay = next_due - time.monotonic()
                    if delay > 0 and self.stop.wait(delay): break
                    cam.software_trigger()
                    next_due = time.monotonic() + settings['interval']
                frame = cam.get_frame(300)
                if frame is None: continue
                frame = rotate(frame, settings['rotation'])
                h, w = frame.shape[:2]
                scale = min(1, 960 / w, 720 / h)
                thumb = cv2.resize(frame, (max(1, int(w * scale)), max(1, int(h * scale)))) if scale < 1 else frame
                ok, jpg = cv2.imencode('.jpg', thumb, [cv2.IMWRITE_JPEG_QUALITY, 80])
                filename = ''
                if settings['save_enabled'] and settings['save_mode'] == 'auto':
                    filename = save_image(frame, settings, self.serial)

                with mutex:
                    self.count += 1
                    self.frame = frame
                    if ok:
                        self.preview = jpg.tobytes()
                        self.preview_seq += 1
                    self.last_capture = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    self.last_filename = filename
                    self.resolution = f'{w} x {h}'
        except Exception as exc:
            with mutex: self.error = str(exc)
            event(f'{self.serial}: {exc}', 'ERROR')
        finally:
            cam.close()
            with mutex: self.running, self.busy = False, False
            event('Camera STOP: ' + self.serial)



@app.get('/api/communication')
def get_communication():
    return jsonify(ok=True, communication={k:capture_config[k] for k in COMM_DEFAULTS})

@app.post('/api/communication')
def set_communication():
    global tcp_service
    data=request.get_json(silent=True) or {}
    for k in COMM_DEFAULTS:
        if k in data: capture_config[k]=data[k]
    if tcp_service:
        tcp_service.stop.set()
        time.sleep(0.2)
        tcp_service.start()
    return jsonify(ok=True)


@app.get('/api/roi')
def get_roi():
    return jsonify(ok=True, roi=capture_config.get('roi', {}))

@app.post('/api/roi')
def set_roi():
    data=request.get_json(silent=True) or {}
    capture_config['roi']={
        'x': int(data.get('x',0)),
        'y': int(data.get('y',0)),
        'w': int(data.get('w',0)),
        'h': int(data.get('h',0))
    }
    save_capture_config()
    return jsonify(ok=True, roi=capture_config['roi'])

@app.get('/api/capture-config')
def get_capture_config():
    return jsonify(ok=True, capture=capture_config)

@app.post('/api/capture-config')
def set_capture_config():
    data = request.get_json(silent=True) or {}
    capture_config.update(data)
    if 'roi' in data and isinstance(data['roi'], dict):
        capture_config['roi'] = {
            'x': int(data['roi'].get('x',0)),
            'y': int(data['roi'].get('y',0)),
            'w': int(data['roi'].get('w',0)),
            'h': int(data['roi'].get('h',0))
        }
    save_capture_config()
    return jsonify(ok=True, capture=capture_config)

def save_detection_image(frame, code, ts):
    if frame is None or getattr(frame, 'size', 0) == 0:
        raise ValueError('Frame kosong, kamera belum menghasilkan image')

    folder=Path(capture_config['output_folder'])
    folder.mkdir(parents=True, exist_ok=True)
    # Production specification: prefix is always 0001
    safe=re.sub(r'[^A-Za-z0-9_-]','_',str(code))
    name=f"0001_{ts.strftime('%Y%m%d')}_{ts.strftime('%H%M%S')}_{safe}.jpg"
    dest=folder/name

    ok = cv2.imwrite(str(dest), frame)
    if not ok:
        raise IOError(f'Gagal menyimpan image: {dest}')

    return str(dest)

def save_debug_image(frame, code, ts):
    folder = Path(capture_config['output_folder']) / 'debug'
    folder.mkdir(parents=True, exist_ok=True)
    safe=re.sub(r'[^A-Za-z0-9_-]','_',str(code))
    name=f"0001_{ts.strftime('%Y%m%d')}_{ts.strftime('%H%M%S')}_{safe}_bbox.jpg"
    dest=folder/name
    cv2.imwrite(str(dest), frame)
    return str(dest)

@app.post('/api/capture-manual')
def capture_manual():
    serial=serial_from_request()
    with mutex:
        sess=sessions.get(serial)
        if not sess or sess.frame is None:
            return fail('Belum ada frame')
        frame=sess.frame.copy()
    roi=capture_config.get('roi',{})
    x,y,w,h=[int(roi.get(k,0)) for k in ('x','y','w','h')]
    if w>0 and h>0:
        eh=int(capture_config.get('expand_horizontal',0))
        ev=int(capture_config.get('expand_vertical',0))
        fh, fw = frame.shape[:2]
        x=max(0, x-eh)
        y=max(0, y-ev)
        x2=min(fw, x+w+2*eh)
        y2=min(fh, y+h+2*ev)
        if x2 <= x or y2 <= y:
            return fail('ROI tidak valid')
        frame=frame[y:y2, x:x2]

    if frame is None or frame.size == 0:
        return fail('Hasil crop kosong, periksa ROI')

    return jsonify(ok=True, image=save_detection_image(frame,'MANUAL',datetime.now()))

@app.get('/api/tcp/status')
def tcp_status():
    with mutex:
        return jsonify(ok=True, status=dict(TCP_MONITOR))

@app.get('/api/tcp/log')
def tcp_log():
    with mutex:
        return jsonify(ok=True, logs=list(tcp_rx_log))


# ============================================
# YOLO MODEL SELECTION API
# ============================================

YOLO_SELECTION_FILE = BASE / 'data' / 'yolo_model_selection.json'


@app.get('/api/yolo/model')
def get_yolo_model():
    with mutex:
        return jsonify(
            ok=True,
            active_model=active_yolo_model,
            models={
                "lama": "Model Lama - best.pt",
                "baru": "Model Baru - best_baru.pt"
            },
            status=yolo_detector.status
        )


@app.post('/api/yolo/model')
def set_yolo_model():
    global yolo_detector, active_yolo_model

    data = request.get_json(silent=True) or {}
    selected_model = data.get('model')

    if selected_model not in YOLO_MODELS:
        return jsonify(
            ok=False,
            error='Pilihan model tidak valid'
        ), 400

    with mutex:
        if inspection_state['running'] or not code_queue.empty() or any(
            s.thread and s.thread.is_alive()
            for s in sessions.values()
        ):
            return jsonify(
                ok=False,
                error='STOP kamera dan tunggu antrean inspeksi selesai sebelum mengganti model'
            ), 409

        if selected_model == active_yolo_model:
            return jsonify(ok=True, active_model=active_yolo_model)

        new_detector = YOLO11Detector(
            model_path=YOLO_MODELS[selected_model],
            confidence=0.5,
            target_class='Label'
        )

        if new_detector.model is None:
            return jsonify(
                ok=False,
                error='Gagal memuat model: ' + str(new_detector.error)
            ), 500

        yolo_detector = new_detector
        active_yolo_model = selected_model

        YOLO_SELECTION_FILE.parent.mkdir(parents=True, exist_ok=True)
        YOLO_SELECTION_FILE.write_text(
            json.dumps({'model': active_yolo_model}, indent=2),
            encoding='utf-8'
        )

    return jsonify(ok=True, active_model=active_yolo_model)

@app.get('/api/inspection/status')
def inspection_api_status():
    with mutex:
        return jsonify(ok=True, inspection=dict(inspection_state), fifo_size=code_queue.qsize())


@app.get('/')
def index(): return render_template('index.html')


@app.get('/api/state')
def state():
    with mutex:
        cameras = []
        for c in db['cameras']:
            session = sessions.setdefault(c['serial'], Session(c['serial']))
            cameras.append({k: c.get(k, '') for k in ('serial', 'name', 'model', 'ip', 'transport')} | {'state': session.public()})
        cam = find_cam(db.get('selected'))
        return jsonify(ok=True, cameras=cameras, selected=db.get('selected'),
                       settings=copy.deepcopy(cam['settings']) if cam else copy.deepcopy(DEFAULTS),
                       logs=list(logs[:60]), sdk_error=SDK_ERROR)


@app.get('/api/scan')
def scan():
    try: return jsonify(ok=True, devices=discover())
    except Exception as exc: return fail(exc)


@app.post('/api/cameras')
def add_camera():
    payload = request.get_json(silent=True) or {}
    serial, name = str(payload.get('serial', '')).strip(), str(payload.get('name', '')).strip()
    if not serial or not name or len(name) > 60: return fail('Nama dan serial wajib diisi')
    try:
        device = next((d for d in discover() if d['serial'] == serial), None)
        if not device: return fail('Kamera tidak ditemukan saat scan')
        with mutex:
            if len(db['cameras']) >= 8: return fail('Maksimal 8 kamera')
            if find_cam(serial): return fail('Kamera sudah terdaftar')
            db['cameras'].append({**device, 'name': name, 'settings': copy.deepcopy(DEFAULTS)})
            if not db.get('selected'): db['selected'] = serial
            sessions[serial] = Session(serial)
            persist()
        event('Camera registered: ' + name)
        return jsonify(ok=True)
    except Exception as exc: return fail(exc)


@app.post('/api/select')
def select_camera():
    serial = str((request.get_json(silent=True) or {}).get('serial', ''))
    with mutex:
        if not find_cam(serial): return fail('Kamera tidak terdaftar')
        db['selected'] = serial
        persist()
    return jsonify(ok=True)


@app.delete('/api/cameras/<serial>')
def remove_camera(serial):
    with mutex:
        if not find_cam(serial): return fail('Kamera tidak ditemukan', 404)
        s = sessions.get(serial)
        if s and (s.busy or s.running or (s.thread and s.thread.is_alive())):
            return fail('STOP kamera tersebut sebelum menghapus')
        db['cameras'] = [c for c in db['cameras'] if c['serial'] != serial]
        if db.get('selected') == serial: db['selected'] = db['cameras'][0]['serial'] if db['cameras'] else None
        sessions.pop(serial, None)
        persist()
    event('Camera removed: ' + serial)
    return jsonify(ok=True)


@app.post('/api/mvs-default')
def load_mvs_default():
    data = request.get_json(silent=True) or {}
    serial = str(data.get('serial') or db.get('selected') or '')

    with mutex:
        cam = find_cam(serial)
        if not cam:
            return fail('Kamera tidak terdaftar', 404)

        session = sessions.setdefault(serial, Session(serial))
        if session.running or session.busy or (session.thread and session.thread.is_alive()):
            return fail('STOP kamera terlebih dahulu')

    try:
        device = HikCamera(serial)
        try:
            device.open({'trigger_mode': 'software'})
            parameters = device.read_image_settings()
        finally:
            device.close()

        if not isinstance(parameters, dict):
            return fail('Gagal membaca parameter MVS')

        with mutex:
            cam = find_cam(serial)
            if not cam:
                return fail('Kamera tidak terdaftar', 404)

            for key in MVS_IMAGE_KEYS:
                if key in parameters:
                    cam['settings'][key] = parameters[key]

            cam['mvs_image_settings'] = {
                key: parameters[key]
                for key in MVS_IMAGE_KEYS
                if key in parameters
            }
            cam['image_source'] = 'mvs'
            persist()

        event('MVS UserSet1 loaded: ' + serial)
        return jsonify(ok=True, settings=cam['settings'])

    except Exception as exc:
        event('MVS read failed: ' + str(exc), 'ERROR')
        return fail('Gagal membaca MVS UserSet1: ' + str(exc))

@app.post('/api/settings')
def update_settings():
    data = request.get_json(silent=True) or {}
    serial = str(data.pop('serial', '') or db.get('selected') or '')
    with mutex:
        cam = find_cam(serial)
        if not cam: return fail('Pilih kamera terlebih dahulu')
        session = sessions.setdefault(serial, Session(serial))
        if session.running or session.busy or (session.thread and session.thread.is_alive()):
            return fail('STOP kamera ini sebelum mengubah setting')     
        try:
            cam['settings'] = settings_valid({**cam['settings'], **data})
        except (ValueError, TypeError) as exc:
            return fail(exc)
        if any(key in data for key in MVS_IMAGE_KEYS):
            cam['image_source'] = 'web'
        persist()

    event('Settings saved: ' + serial)
    return jsonify(ok=True)


def serial_from_request():
    data = request.get_json(silent=True) or {}
    return str(data.get('serial') or db.get('selected') or '')


@app.post('/api/start')
def start():
    serial = serial_from_request()
    with mutex:
        cam = find_cam(serial)
        if not cam: return fail('Kamera belum terdaftar')
        try: sessions.setdefault(serial, Session(serial)).start({**cam['settings'], 'image_source': cam.get('image_source', 'mvs')})
        except ValueError as exc: return fail(exc)
    return jsonify(ok=True)


@app.post('/api/stop')
def stop():
    serial = serial_from_request()
    with mutex:
        s = sessions.get(serial)
        if s: s.stop.set()
    return jsonify(ok=True)


@app.post('/api/start-all')
def start_all():
    started, skipped = [], []
    with mutex:
        for cam in db['cameras']:
            s = sessions.setdefault(cam['serial'], Session(cam['serial']))
            try: s.start({**cam['settings'], 'image_source': cam.get('image_source', 'mvs')}); started.append(cam['serial'])
            except ValueError: skipped.append(cam['serial'])
    return jsonify(ok=True, started=started, skipped=skipped)


@app.post('/api/stop-all')
def stop_all():
    with mutex:
        for s in sessions.values(): s.stop.set()
    return jsonify(ok=True)


@sock.route('/ws/preview/<serial>')
def websocket_preview(ws, serial):
    last_seq = -1
    while True:
        try:
            with mutex:
                session = sessions.get(serial)
                if session is None:
                    return
                seq = session.preview_seq
                frame_data = session.preview
            if frame_data is not None and seq != last_seq:
                ws.send(frame_data)
                last_seq = seq
            else:
                time.sleep(0.01)
        except Exception as exc:
            print('WebSocket preview error:', exc)
            return


@app.get('/api/preview/<serial>.jpg')
def preview(serial):
    with mutex:
        s = sessions.get(serial)
        data = s.preview if s else None
    if data is None: return ('', 204)
    response = send_file(io.BytesIO(data), mimetype='image/jpeg')
    response.headers['Cache-Control'] = 'no-store, max-age=0'
    return response


@app.post('/api/save-current')
def save_current():
    serial = serial_from_request()
    with mutex:
        cam, s = find_cam(serial), sessions.get(serial)
        if not cam or not s or s.frame is None: return fail('Belum ada gambar dari kamera ini')
        frame, settings = s.frame.copy(), copy.deepcopy(cam['settings'])
    try:
        last_filename = save_image(frame, settings, serial)
        with mutex: s.last_filename = last_filename
        event('Manual saved: ' + last_filename)
        return jsonify(ok=True, filename=last_filename)
    except Exception as exc: return fail(exc)


@app.post('/api/browse-folder')
def browse_folder():
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True)
        folder = filedialog.askdirectory(parent=root, title='Pilih folder penyimpanan')
        root.destroy()
        return jsonify(ok=True, folder=folder)
    except Exception as exc: return fail('Dialog folder tidak tersedia. Ketik path manual: ' + str(exc))


if __name__ == '__main__':
    tcp_service=TCPServerService()
    tcp_service.start()
    threading.Thread(target=inspection_worker, daemon=True).start()
    app.run(host='127.0.0.1', port=5000, threaded=True, debug=False)
