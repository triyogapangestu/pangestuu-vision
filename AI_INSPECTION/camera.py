"""
camera_hikrobot.py - Modul untuk kamera Hikrobot IDMVS
"""

import numpy as np
import cv2
import time

class HikrobotCamera:
    """Kelas untuk mengelola kamera Hikrobot MVS"""
    
    def __init__(self, serial_number=None):
        self.serial_number = serial_number
        self.camera = None
        self.is_open = False
        
    def find_camera(self):
        """Mencari kamera yang terhubung"""
        try:
            from hikrobot import DeviceManager
            if self.serial_number:
                device_info = DeviceManager.find_camera(self.serial_number)
            else:
                devices = DeviceManager.enumerate()
                if devices.nDeviceNum == 0:
                    print("❌ Tidak ada kamera ditemukan")
                    return None
                device_info = devices[0]
                print(f"✅ Kamera ditemukan: {device_info.strSerialNumber}")
            return device_info
        except Exception as e:
            print(f"❌ Error mencari kamera: {e}")
            return None
    
    def open(self):
        """Membuka koneksi ke kamera"""
        try:
            from hikrobot import CameraDevice, DeviceManager
            
            device_info = self.find_camera()
            if device_info is None:
                return False
            
            self.camera = CameraDevice(device_info)
            if not self.camera.create_handle_and_open():
                print("❌ Gagal membuka kamera")
                return False
            
            self.is_open = True
            print("✅ Kamera berhasil dibuka")
            return True
            
        except Exception as e:
            print(f"❌ Error membuka kamera: {e}")
            return False
    
    def capture_frame(self, timeout_ms=1000):
        """Mengambil satu frame dari kamera"""
        if not self.is_open:
            if not self.open():
                return None
        
        try:
            from hikrobot import CameraDevice
            
            self.camera.start_grabbing()
            frame = self.camera.get_one_frame(timeout_ms)
            self.camera.stop_grabbing()
            
            if not frame:
                return None
            
            raw_bytes, info = frame
            rgb_bytes = self.camera.convert_to_rgb(raw_bytes, info)
            
            img_array = np.frombuffer(rgb_bytes, dtype=np.uint8)
            img = img_array.reshape((info.nHeight, info.nWidth, 3))
            
            # Konversi RGB ke BGR (format OpenCV)
            img_bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
            
            return img_bgr
            
        except Exception as e:
            print(f"❌ Error mengambil frame: {e}")
            return None
    
    def close(self):
        """Menutup koneksi ke kamera"""
        if self.camera and self.is_open:
            try:
                self.camera.stop_grabbing()
                self.camera.close_and_destroy()
                self.is_open = False
                print("✅ Kamera ditutup")
            except Exception as e:
                print(f"❌ Error menutup kamera: {e}")
    
    def __enter__(self):
        self.open()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def simulate_camera():
    """Fungsi simulasi untuk testing tanpa kamera nyata"""
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    
    # Buat gradien warna
    for i in range(480):
        for j in range(640):
            img[i, j] = [i % 255, j % 255, (i + j) % 255]
    
    # Tambahkan teks
    cv2.putText(img, "HIKROBOT VISION", (150, 240), 
                cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 3)
    cv2.putText(img, "MODE: SIMULASI", (220, 280), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    
    # Gambar barcode palsu sebagai contoh
    cv2.rectangle(img, (250, 300), (390, 340), (255, 255, 255), -1)
    for i in range(0, 140, 10):
        cv2.rectangle(img, (250 + i, 300), (250 + i + 4, 340), (0, 0, 0), -1)
    
    return img