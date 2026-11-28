"""
camera_gige.py - Modul Kamera GigE Hikrobot
Versi Lengkap - Fixed
"""

import sys
import os
import cv2
import numpy as np
from ctypes import *
import time

sys.path.append(os.path.join(os.path.dirname(__file__), 'MvImport'))

try:
    from MvImport.MvCameraControl_class import *
    from MvImport.CameraParams_header import *
    SDK_AVAILABLE = True
    print("SDK Hikrobot tersedia")
except ImportError as e:
    SDK_AVAILABLE = False
    print("SDK Hikrobot tidak tersedia:", e)


class HikrobotGigECamera:
    def __init__(self):
        self.cam = None
        self.is_open = False
        self.device_list = None
        self.device_info = None
        self.width = 0
        self.height = 0
        self.payload_size = 0

    def find_cameras(self):
        if not SDK_AVAILABLE:
            return []
        try:
            self.cam = MvCamera()
            device_list = MV_CC_DEVICE_INFO_LIST()
            ret = self.cam.MV_CC_EnumDevices(MV_GIGE_DEVICE | MV_USB_DEVICE, device_list)
            if ret != 0:
                print("Enum devices failed:", ret)
                return []
            
            cameras = []
            for i in range(device_list.nDeviceNum):
                device = cast(device_list.pDeviceInfo[i], POINTER(MV_CC_DEVICE_INFO)).contents
                
                if device.nTLayerType == MV_GIGE_DEVICE:
                    info = device.SpecialInfo.stGigEInfo
                    ip_int = info.nCurrentIp
                    ip = str(ip_int & 0xFF) + "." + str((ip_int >> 8) & 0xFF) + "." + str((ip_int >> 16) & 0xFF) + "." + str((ip_int >> 24) & 0xFF)
                    serial = bytes(info.chSerialNumber).decode('utf-8', errors='ignore').strip('\x00')
                    model = bytes(info.chModelName).decode('utf-8', errors='ignore').strip('\x00')
                    cameras.append({
                        'index': i, 'type': 'GigE', 'ip': ip,
                        'serial': serial, 'model': model
                    })
                elif device.nTLayerType == MV_USB_DEVICE:
                    info = device.SpecialInfo.stUsb3VInfo
                    serial = bytes(info.chSerialNumber).decode('utf-8', errors='ignore').strip('\x00')
                    model = bytes(info.chModelName).decode('utf-8', errors='ignore').strip('\x00')
                    cameras.append({
                        'index': i, 'type': 'USB', 'ip': 'USB',
                        'serial': serial, 'model': model
                    })
            
            self.device_list = device_list
            print("Ditemukan", len(cameras), "kamera")
            return cameras
        except Exception as e:
            print("Error find cameras:", e)
            return []

    def open(self, index=0):
        if not SDK_AVAILABLE:
            return False
        try:
            if self.device_list is None:
                self.find_cameras()
                if self.device_list is None or self.device_list.nDeviceNum == 0:
                    return False
            
            self.cam = MvCamera()
            device_info = cast(self.device_list.pDeviceInfo[index], POINTER(MV_CC_DEVICE_INFO)).contents
            self.device_info = device_info
            
            ret = self.cam.MV_CC_CreateHandle(device_info)
            if ret != 0:
                print("Create handle failed:", ret)
                return False
            
            ret = self.cam.MV_CC_OpenDevice(MV_ACCESS_Exclusive, 0)
            if ret != 0:
                print("Open device failed:", ret)
                self.cam.MV_CC_DestroyHandle()
                return False
            
            # Konfigurasi stream
            if device_info.nTLayerType == MV_GIGE_DEVICE:
                packet_size = self.cam.MV_CC_GetOptimalPacketSize()
                if packet_size > 0:
                    self.cam.MV_CC_SetIntValue("GevSCPSPacketSize", packet_size)
                    print("Packet Size:", packet_size)
            
            self.is_open = True
            print("Kamera terbuka")
            return True
        except Exception as e:
            print("Error open camera:", e)
            return False

    def get_param(self, param_name):
        if not self.is_open:
            return None
        try:
            value = c_uint()
            if self.cam.MV_CC_GetUIntValue(param_name, value) == 0:
                return value.value
            value_int = c_int()
            if self.cam.MV_CC_GetIntValue(param_name, value_int) == 0:
                return value_int.value
            value_float = c_float()
            if self.cam.MV_CC_GetFloatValue(param_name, value_float) == 0:
                return value_float.value
            return None
        except:
            return None

    def set_param(self, param_name, value):
        if not self.is_open:
            return False
        try:
            if self.cam.MV_CC_SetUIntValue(param_name, value) == 0:
                return True
            if self.cam.MV_CC_SetIntValue(param_name, value) == 0:
                return True
            if self.cam.MV_CC_SetFloatValue(param_name, value) == 0:
                return True
            return False
        except:
            return False

    def get_resolution(self):
        if not self.is_open:
            return 0, 0
        try:
            w = self.get_param('Width') or 0
            h = self.get_param('Height') or 0
            return w, h
        except:
            return 0, 0

    def get_roi(self):
        if not self.is_open:
            return {'x': 0, 'y': 0, 'width': 0, 'height': 0}
        try:
            return {
                'x': self.get_param("OffsetX") or 0,
                'y': self.get_param("OffsetY") or 0,
                'width': self.get_param("Width") or 0,
                'height': self.get_param("Height") or 0
            }
        except:
            return {'x': 0, 'y': 0, 'width': 0, 'height': 0}

    def set_exposure(self, value_us):
        return self.set_param("ExposureTime", value_us)

    def get_exposure(self):
        return self.get_param("ExposureTime")

    def set_gain(self, value):
        return self.set_param("Gain", value)

    def get_gain(self):
        return self.get_param("Gain")

    def set_roi(self, x, y, width, height):
        if not self.is_open:
            return False
        try:
            if width > 0: self.set_param("Width", width)
            if height > 0: self.set_param("Height", height)
            self.set_param("OffsetX", x)
            self.set_param("OffsetY", y)
            return True
        except:
            return False

    def capture_frame(self, timeout_ms=3000):
        """Ambil frame dari kamera"""
        if not self.is_open:
            return None
        
        try:
            # Dapatkan payload size dari parameter
            payload = self.get_param('PayloadSize')
            if not payload or payload <= 0:
                payload = 4096 * 4096
            
            # Start grabbing
            ret = self.cam.MV_CC_StartGrabbing()
            if ret != 0:
                print("StartGrabbing failed:", ret)
                return None
            
            # Ambil frame
            stParam = MV_FRAME_OUT_INFO_EX()
            pData = (c_ubyte * payload)()
            ret = self.cam.MV_CC_GetOneFrameTimeout(pData, payload, stParam, timeout_ms)
            
            # Stop grabbing
            self.cam.MV_CC_StopGrabbing()
            
            if ret != 0:
                print("GetOneFrameTimeout failed:", ret)
                return None
            
            width = stParam.nWidth
            height = stParam.nHeight
            pixel_type = stParam.enPixelType
            
            print("Frame:", width, "x", height, "pixel_type:", hex(pixel_type))
            
            if width == 0 or height == 0:
                return None
            
            # Konversi pixel
            if pixel_type == 0x010C0001:  # Bayer RG 8
                img_array = np.frombuffer(pData, dtype=np.uint8, count=width*height)
                img = img_array.reshape((height, width))
                img = cv2.cvtColor(img, cv2.COLOR_BAYER_RG2BGR)
            elif pixel_type == 0x010C0004:  # Bayer RG 10
                img_array = np.frombuffer(pData, dtype=np.uint16, count=width*height)
                img = img_array.reshape((height, width))
                img = cv2.cvtColor(img, cv2.COLOR_BAYER_RG2BGR)
                img = (img / 4).astype(np.uint8)
            elif pixel_type == 0x02180015:  # RGB 8
                img_array = np.frombuffer(pData, dtype=np.uint8, count=width*height*3)
                img = img_array.reshape((height, width, 3))
                img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
            elif pixel_type == 0x01080001:  # Mono 8
                img_array = np.frombuffer(pData, dtype=np.uint8, count=width*height)
                img = img_array.reshape((height, width))
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
            else:
                # Default coba RGB
                try:
                    img_array = np.frombuffer(pData, dtype=np.uint8, count=width*height*3)
                    img = img_array.reshape((height, width, 3))
                except:
                    img_array = np.frombuffer(pData, dtype=np.uint8, count=width*height)
                    img = img_array.reshape((height, width))
                    img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
            
            return img
        except Exception as e:
            print("Capture error:", e)
            return None

    def close(self):
        if self.is_open:
            try:
                self.cam.MV_CC_StopGrabbing()
                self.cam.MV_CC_CloseDevice()
                self.cam.MV_CC_DestroyHandle()
                self.is_open = False
                print("Kamera ditutup")
            except:
                pass


def simulate_camera():
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    for i in range(480):
        for j in range(640):
            img[i, j] = [i % 255, j % 255, (i + j) % 255]
    cv2.putText(img, "HIKROBOT GIGE", (150, 220),
                cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 3)
    cv2.putText(img, "MODE: SIMULASI", (230, 260),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    return img


if __name__ == "__main__":
    print("=" * 50)
    print("TEST KAMERA GIGE HIKROBOT")
    print("=" * 50)
    
    cam = HikrobotGigECamera()
    cameras = cam.find_cameras()
    
    if cameras:
        print("\nDaftar Kamera:")
        for i, c in enumerate(cameras):
            print("  [" + str(i) + "] " + c['type'] + " IP: " + c['ip'] + " Serial: " + c['serial'] + " Model: " + c['model'])
        
        if cam.open(0):
            print("\nInfo Kamera:")
            print("  Resolusi:", cam.get_resolution())
            print("  Exposure:", cam.get_exposure(), "us")
            print("  Gain:", cam.get_gain())
            
            frame = cam.capture_frame()
            if frame is not None:
                print("  Frame berhasil diambil:", frame.shape)
                cv2.imshow("Kamera", frame)
                cv2.waitKey(0)
                cv2.destroyAllWindows()
            else:
                print("  Gagal mengambil frame")
            
            cam.close()
    else:
        print("Tidak ada kamera ditemukan")