"""
app.py - HIKROBOT VISION SYSTEM
Kamera GigE + Barcode + ROI Control + Dashboard
"""

from flask import Flask, render_template, Response, jsonify, request
import cv2
import numpy as np
import time
import os
import base64
from io import BytesIO
from PIL import Image
import threading
import json

# Import modul kamera
from camera_gige import HikrobotGigECamera, simulate_camera, SDK_AVAILABLE

app = Flask(__name__)

# ============================================================
# INISIALISASI KAMERA
# ============================================================

USE_REAL_CAMERA = True  # Set True untuk kamera nyata
camera = None
camera_info = None
camera_lock = threading.Lock()

if USE_REAL_CAMERA and SDK_AVAILABLE:
    camera = HikrobotGigECamera()
    cameras = camera.find_cameras()
    if cameras:
        print(f"✅ Ditemukan {len(cameras)} kamera GigE")
        for i, c in enumerate(cameras):
            print(f"  [{i}] {c['ip']} - {c['model']}")
        
        if camera.open(0):
            camera_info = cameras[0]
            print(f"✅ Kamera {camera_info['model']} berhasil dibuka")
        else:
            print("❌ Gagal membuka kamera")
            USE_REAL_CAMERA = False
    else:
        print("❌ Tidak ada kamera GigE ditemukan")
        USE_REAL_CAMERA = False

if not USE_REAL_CAMERA:
    print("⚠️ Mode SIMULASI aktif")

# ============================================================
# BARCODE READER
# ============================================================

def read_barcode(image):
    try:
        from pyzbar.pyzbar import decode
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        results = []
        for obj in decode(gray):
            results.append({
                'data': obj.data.decode('utf-8'),
                'type': obj.type,
                'points': [(obj.rect.left, obj.rect.top),
                           (obj.rect.left + obj.rect.width, obj.rect.top),
                           (obj.rect.left + obj.rect.width, obj.rect.top + obj.rect.height),
                           (obj.rect.left, obj.rect.top + obj.rect.height)]
            })
        return results
    except:
        return []

def draw_barcodes(image, barcodes):
    img = image.copy()
    for b in barcodes:
        pts = np.array(b['points'], dtype=np.int32)
        cv2.polylines(img, [pts], True, (0, 255, 0), 2)
        cv2.putText(img, f"{b['type']}: {b['data']}", (pts[0][0], pts[0][1] - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
    return img

# ============================================================
# STATS
# ============================================================

stats = {
    'frames': 0,
    'barcodes': 0,
    'fps': 0
}

frame_count = 0
fps_time = time.time()

# ============================================================
# FLASK ROUTES
# ============================================================

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/video_feed')
def video_feed():
    def generate():
        global frame_count, fps_time, stats
        
        while True:
            with camera_lock:
                if USE_REAL_CAMERA and camera:
                    frame = camera.capture_frame()
                    if frame is None:
                        frame = simulate_camera()
                else:
                    frame = simulate_camera()
            
            if frame is None:
                frame = simulate_camera()
            
            # Barcode
            barcodes = read_barcode(frame)
            stats['barcodes'] = len(barcodes)
            frame = draw_barcodes(frame, barcodes)
            
            # FPS
            frame_count += 1
            if time.time() - fps_time >= 1.0:
                stats['fps'] = frame_count
                frame_count = 0
                fps_time = time.time()
            
            stats['frames'] += 1
            
            # Info overlay
            cv2.putText(frame, f"FPS: {stats['fps']} | Barcode: {len(barcodes)}", 
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            # ROI info
            if USE_REAL_CAMERA and camera:
                roi = camera.get_roi()
                cv2.putText(frame, f"ROI: {roi['width']}x{roi['height']}", 
                            (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 200, 0), 2)
            
            # Kirim ke stream
            ret, jpeg = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + 
                   jpeg.tobytes() + b'\r\n\r\n')
            time.sleep(0.033)  # ~30 fps
    
    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/snapshot')
def snapshot():
    with camera_lock:
        if USE_REAL_CAMERA and camera:
            frame = camera.capture_frame()
            if frame is None:
                frame = simulate_camera()
        else:
            frame = simulate_camera()
    
    if frame is None:
        frame = simulate_camera()
    
    barcodes = read_barcode(frame)
    frame = draw_barcodes(frame, barcodes)
    
    # Base64
    img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    pil = Image.fromarray(img_rgb)
    buf = BytesIO()
    pil.save(buf, format='JPEG', quality=85)
    img64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    
    return jsonify({
        'success': True,
        'image': img64,
        'barcodes': barcodes,
        'count': len(barcodes)
    })

@app.route('/api/status')
def status():
    roi = {}
    if USE_REAL_CAMERA and camera:
        roi = camera.get_roi()
    
    return jsonify({
        'mode': 'real' if USE_REAL_CAMERA else 'simulate',
        'sdk_available': SDK_AVAILABLE,
        'camera_connected': USE_REAL_CAMERA and camera is not None,
        'camera_info': camera_info,
        'roi': roi,
        'stats': stats
    })

@app.route('/api/camera/scan')
def scan_cameras():
    if not SDK_AVAILABLE:
        return jsonify({'error': 'SDK tidak tersedia'}), 500
    
    if camera is None:
        return jsonify({'error': 'Kamera tidak terinisialisasi'}), 500
    
    cameras = camera.find_cameras()
    return jsonify({'cameras': cameras})

@app.route('/api/camera/set_roi', methods=['POST'])
def set_roi():
    if not USE_REAL_CAMERA or camera is None:
        return jsonify({'error': 'Kamera tidak tersedia'}), 400
    
    data = request.get_json()
    x = data.get('x', 0)
    y = data.get('y', 0)
    width = data.get('width', 0)
    height = data.get('height', 0)
    
    success = camera.set_roi(x, y, width, height)
    return jsonify({
        'success': success,
        'roi': camera.get_roi()
    })

@app.route('/api/camera/get_roi', methods=['GET'])
def get_roi():
    if not USE_REAL_CAMERA or camera is None:
        return jsonify({'error': 'Kamera tidak tersedia'}), 400
    
    roi = camera.get_roi()
    return jsonify(roi)

@app.route('/api/camera/set_exposure', methods=['POST'])
def set_exposure():
    if not USE_REAL_CAMERA or camera is None:
        return jsonify({'error': 'Kamera tidak tersedia'}), 400
    
    data = request.get_json()
    value = data.get('value', 10000)
    
    success = camera.set_exposure(value)
    return jsonify({
        'success': success,
        'exposure': camera.get_exposure()
    })

@app.route('/api/camera/get_exposure', methods=['GET'])
def get_exposure():
    if not USE_REAL_CAMERA or camera is None:
        return jsonify({'error': 'Kamera tidak tersedia'}), 400
    
    exposure = camera.get_exposure()
    return jsonify({'exposure': exposure})

@app.route('/api/camera/set_gain', methods=['POST'])
def set_gain():
    if not USE_REAL_CAMERA or camera is None:
        return jsonify({'error': 'Kamera tidak tersedia'}), 400
    
    data = request.get_json()
    value = data.get('value', 0)
    
    success = camera.set_gain(value)
    return jsonify({
        'success': success,
        'gain': camera.get_gain()
    })

@app.route('/api/camera/get_gain', methods=['GET'])
def get_gain():
    if not USE_REAL_CAMERA or camera is None:
        return jsonify({'error': 'Kamera tidak tersedia'}), 400
    
    gain = camera.get_gain()
    return jsonify({'gain': gain})

@app.route('/api/camera/reconnect', methods=['POST'])
def reconnect():
    global USE_REAL_CAMERA, camera
    
    if camera:
        camera.close()
    
    if SDK_AVAILABLE:
        camera = HikrobotGigECamera()
        if camera.open(0):
            USE_REAL_CAMERA = True
            return jsonify({'success': True, 'message': 'Kamera berhasil dihubungkan'})
        else:
            USE_REAL_CAMERA = False
            return jsonify({'success': False, 'message': 'Gagal menghubungkan kamera'})
    else:
        return jsonify({'success': False, 'message': 'SDK tidak tersedia'})

# ============================================================
# MAIN
# ============================================================

if __name__ == '__main__':
    print("=" * 60)
    print("🔍 HIKROBOT VISION SYSTEM - GIGE CAMERA")
    print("=" * 60)
    print(f"📷 Mode: {'REAL' if USE_REAL_CAMERA else 'SIMULASI'}")
    print(f"📦 SDK: {'TERSEDIA' if SDK_AVAILABLE else 'TIDAK TERSEDIA'}")
    print("=" * 60)
    print("🌐 http://localhost:5000")
    print("=" * 60)
    
    app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)