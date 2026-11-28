"""HIKROBOT MVS camera adapter. Requires Windows, MVS SDK and a compatible GigE camera."""
import os
import sys
import time
from ctypes import byref, c_ubyte, sizeof, memset
from pathlib import Path
MVS_USER_SET = "UserSet1"
from ctypes import byref, c_ubyte, sizeof, memset

SDK_DIR = os.environ.get('MVS_PYTHON_PATH', r'C:\Program Files (x86)\MVS\Development\Samples\Python\MvImport')
if SDK_DIR not in sys.path:
    sys.path.insert(0, SDK_DIR)

try:
    from MvCameraControl_class import MvCamera, MV_CC_DEVICE_INFO_LIST, MV_CC_DEVICE_INFO, MV_FRAME_OUT_INFO_EX
    from CameraParams_const import MV_GIGE_DEVICE, MV_USB_DEVICE
    SDK_ERROR = None
except Exception as exc:
    SDK_ERROR = str(exc)
    MvCamera = None


def _check(code, operation):
    if code != 0:
        raise RuntimeError(f'{operation} gagal: 0x{code & 0xffffffff:08X}')


def _decode(buf):
    try:
        return bytes(buf).split(b'\x00')[0].decode('utf-8', 'replace').strip()
    except Exception:
        return ''


def discover():
    if SDK_ERROR:
        raise RuntimeError(f'MVS SDK belum siap: {SDK_ERROR}. Periksa MVS_PYTHON_PATH.')
    devices = MV_CC_DEVICE_INFO_LIST()
    _check(MvCamera.MV_CC_EnumDevices(MV_GIGE_DEVICE | MV_USB_DEVICE, devices), 'EnumDevices')
    found = []
    for i in range(devices.nDeviceNum):
        dev = devices.pDeviceInfo[i].contents
        if dev.nTLayerType == MV_GIGE_DEVICE:
            info = dev.SpecialInfo.stGigEInfo
            serial = _decode(info.chSerialNumber)
            model = _decode(info.chModelName)
            ip_num = int(info.nCurrentIp)
            ip = '.'.join(str((ip_num >> shift) & 255) for shift in (24, 16, 8, 0))
            transport = 'GigE'
        elif dev.nTLayerType == MV_USB_DEVICE:
            info = dev.SpecialInfo.stUsb3VInfo
            serial = _decode(info.chSerialNumber)
            model = _decode(info.chModelName)
            ip = ''
            transport = 'USB3'
        else:
            continue
        found.append({'serial': serial or f'{transport}-{i}', 'model': model, 'ip': ip, 'transport': transport, 'index': i})
    return found


class HikCamera:
    def __init__(self, serial):
        self.serial = serial
        self.cam = None
        self.opened = False
        self.grabbing = False
        self.buffer = None
        self.frame_info = None

    def open(self, settings):
        if SDK_ERROR:
            raise RuntimeError(f'MVS SDK belum siap: {SDK_ERROR}')
        device_list = MV_CC_DEVICE_INFO_LIST()
        _check(MvCamera.MV_CC_EnumDevices(MV_GIGE_DEVICE | MV_USB_DEVICE, device_list), 'EnumDevices')
        target = None
        for i in range(device_list.nDeviceNum):
            dev = device_list.pDeviceInfo[i].contents
            if dev.nTLayerType == MV_GIGE_DEVICE:
                s = _decode(dev.SpecialInfo.stGigEInfo.chSerialNumber)
            elif dev.nTLayerType == MV_USB_DEVICE:
                s = _decode(dev.SpecialInfo.stUsb3VInfo.chSerialNumber)
            else:
                continue
            if s == self.serial:
                target = dev
                break
        if target is None:
            raise RuntimeError(f'Kamera serial {self.serial} tidak ditemukan. Klik Scan Camera.')
        self.cam = MvCamera()
        try:
            _check(self.cam.MV_CC_CreateHandle(target), 'CreateHandle')
            _check(self.cam.MV_CC_OpenDevice(), 'OpenDevice')
            self.opened = True
            if target.nTLayerType == MV_GIGE_DEVICE:
                try:
                    packet = self.cam.MV_CC_GetOptimalPacketSize()
                    if packet > 0:
                        self.cam.MV_CC_SetIntValue('GevSCPSPacketSize', packet)
                except Exception:
                    pass
            
            self._load_mvs_userset()

            if settings.get('image_source') == 'web':
                self.apply_image_settings(settings)

            self._configure(settings)


            _check(
             self.cam.MV_CC_StartGrabbing(),
                  'StartGrabbing'
            )
            self.grabbing = True
            self.buffer = (c_ubyte * (120 * 1024 * 1024))()
            self.frame_info = MV_FRAME_OUT_INFO_EX()
        except Exception:
            self.close()
            raise

    def _set_enum_string(self, name, value):
        fn = getattr(self.cam, 'MV_CC_SetEnumValueByString', None)
        if fn is None:
            raise RuntimeError(f'SDK tidak menyediakan SetEnumValueByString untuk {name}')
        _check(fn(name, value), f'{name}={value}')
    
    def _load_mvs_userset(self):
        """Muat parameter yang sudah disimpan di MVS."""
        print(f"[KALARRA] Loading MVS {MVS_USER_SET}")

        self._set_enum_string(
            "UserSetSelector",
            MVS_USER_SET
        )

        _check(
            self.cam.MV_CC_SetCommandValue("UserSetLoad"),
            "UserSetLoad"
        )

        print(f"[KALARRA] {MVS_USER_SET} loaded")

        # Verifikasi Exposure aktif
        try:
            from MvCameraControl_class import MVCC_FLOATVALUE

            exposure = MVCC_FLOATVALUE()

            ret = self.cam.MV_CC_GetFloatValue(
                "ExposureTime",
                exposure
            )

            if ret == 0:
                print(
                    "[KALARRA] MVS Exposure: "
                    f"{exposure.fCurValue:.2f} us"
                )
            else:
                print(
                    "[KALARRA] Exposure read failed: "
                    f"0x{ret & 0xffffffff:08X}"
                )

        except Exception as exc:
            print(
                "[KALARRA] Exposure verification: "
                f"{exc}"
            )

    
    def read_image_settings(self):
        from MvCameraControl_class import MVCC_FLOATVALUE, MVCC_ENUMVALUE
        from ctypes import c_bool, byref

        result = {}

        for key, node in [
            ('exposure', 'ExposureTime'),
            ('gain', 'Gain'),
            ('gamma', 'Gamma')
        ]:
            value = MVCC_FLOATVALUE()
            ret = self.cam.MV_CC_GetFloatValue(node, value)

            if ret == 0:
                result[key] = float(value.fCurValue)
            else:
                print(f"[MVS] {node} read failed: 0x{ret & 0xffffffff:08X}")

        for key, node in [
            ('auto_exposure', 'ExposureAuto'),
            ('auto_gain', 'GainAuto')
        ]:
            value = MVCC_ENUMVALUE()
            ret = self.cam.MV_CC_GetEnumValue(node, value)

            if ret == 0:
                result[key] = int(value.nCurValue) != 0
            else:
                print(f"[MVS] {node} read failed: 0x{ret & 0xffffffff:08X}")
        
        value = c_bool(False)
        ret = self.cam.MV_CC_GetBoolValue('GammaEnable', value)

        if ret == 0:
            result['gamma_enabled'] = bool(value.value)
        else:
            print(f"[MVS] GammaEnable read failed: 0x{ret & 0xffffffff:08X}")


        if ret == 0:
            result['gamma_enabled'] = bool(value.value)
        else:
            print(f"[MVS] GammaEnable read failed: 0x{ret & 0xffffffff:08X}")


        print("[MVS] Image settings result:", result)
        return result


    def apply_image_settings(self, s):
        if not s:
            return

        cam = self.cam

        if 'auto_exposure' in s:
            _check(cam.MV_CC_SetEnumValue('ExposureAuto', 2 if s['auto_exposure'] else 0), 'ExposureAuto')

        if 'exposure' in s and not s.get('auto_exposure', False):
            _check(cam.MV_CC_SetFloatValue('ExposureTime', float(s['exposure'])), 'ExposureTime')

        if 'auto_gain' in s:
            _check(cam.MV_CC_SetEnumValue('GainAuto', 2 if s['auto_gain'] else 0), 'GainAuto')

        if 'gain' in s and not s.get('auto_gain', False):
            _check(cam.MV_CC_SetFloatValue('Gain', float(s['gain'])), 'Gain')

        if 'gamma_enabled' in s:
            _check(cam.MV_CC_SetBoolValue('GammaEnable', bool(s['gamma_enabled'])), 'GammaEnable')

        if 'gamma' in s and s.get('gamma_enabled', False):
            _check(cam.MV_CC_SetFloatValue('Gamma', float(s['gamma'])), 'Gamma')

        print('[KALARRA] Web image settings applied')

    def _configure(self, s):
        """
        Pertahankan Exposure, Gain, Gamma dari MVS UserSet1.
        KALARRA hanya mengatur trigger untuk proses capture.
        """
        cam = self.cam

        # Aktifkan trigger mode
        _check(
            cam.MV_CC_SetEnumValue("TriggerMode", 1),
            "TriggerMode"
        )

        if s["trigger_mode"] == "software":
            _check(
                cam.MV_CC_SetEnumValue("TriggerSource", 7),
                "TriggerSource Software"
            )
            print("[KALARRA] Software Trigger enabled")

        else:
            self._set_enum_string(
                "TriggerSource",
                s["trigger_line"]
            )

            self._set_enum_string(
                "TriggerActivation",
                s["trigger_edge"]
            )

            print(
                "[KALARRA] Hardware Trigger: "
                f"{s['trigger_line']} / {s['trigger_edge']}"
            )

        # Jangan set ExposureTime, ExposureAuto,
        # Gain, GainAuto, Gamma, atau GammaEnable.
        # Semua mengikuti UserSet1 yang disimpan di MVS.

        print(
            "[KALARRA] Camera image settings "
            "follow MVS UserSet1"
        )

        # Keep the camera's native PixelFormat. Never force RGB8Packed: many
        # HIKROBOT color cameras expose BayerRG8 instead. Conversion is per frame.
        # The nPixelType returned with each frame is the source of truth.

    def software_trigger(self):
        _check(self.cam.MV_CC_SetCommandValue('TriggerSoftware'), 'TriggerSoftware')

    def get_frame(self, timeout_ms=350):
        import numpy as np
        import cv2
        memset(byref(self.frame_info), 0, sizeof(self.frame_info))
        result = self.cam.MV_CC_GetOneFrameTimeout(self.buffer, len(self.buffer), self.frame_info, timeout_ms)
        if result != 0:
            # SDK timeout code: MV_E_NODATA / MV_E_TIMEOUT; no frame is normal while waiting for hardware trigger.
            if (result & 0xffffffff) in (0x80000007, 0x8000000c):
                return None
            raise RuntimeError(f'GetOneFrameTimeout: 0x{result & 0xffffffff:08X}')
        h, w = int(self.frame_info.nHeight), int(self.frame_info.nWidth)
        if h <= 0 or w <= 0:
            return None
        pixel_type = int(self.frame_info.enPixelType) & 0xffffffff
        frame_len = int(self.frame_info.nFrameLen)
        if frame_len <= 0 or frame_len > len(self.buffer):
            raise RuntimeError(f'Frame length tidak valid: {frame_len}')

        # PFNC pixel types, checked per acquired frame so each camera can use
        # a different native pixel format without changing camera settings.
        bayer_codes = {
            0x01080009: cv2.COLOR_BayerRG2BGR,  # BayerRG8
            0x0108000B: cv2.COLOR_BayerBG2BGR,  # BayerBG8
            0x01080008: cv2.COLOR_BayerGR2BGR,  # BayerGR8
            0x0108000A: cv2.COLOR_BayerGB2BGR,  # BayerGB8
        }
        mono8 = 0x01080001
        rgb8 = 0x02180014
        bgr8 = 0x02180015
        if pixel_type in bayer_codes or pixel_type == mono8:
            needed = w * h
            if frame_len < needed:
                raise RuntimeError(f'Frame 8-bit terlalu pendek: {frame_len} < {needed}')
            raw = np.ctypeslib.as_array(self.buffer)[:needed].copy().reshape(h, w)
            if pixel_type == mono8:
                return cv2.cvtColor(raw, cv2.COLOR_GRAY2BGR)
            return cv2.cvtColor(raw, bayer_codes[pixel_type])
        if pixel_type in (rgb8, bgr8):
            needed = w * h * 3
            if frame_len < needed:
                raise RuntimeError(f'Frame RGB/BGR terlalu pendek: {frame_len} < {needed}')
            raw = np.ctypeslib.as_array(self.buffer)[:needed].copy().reshape(h, w, 3)
            return cv2.cvtColor(raw, cv2.COLOR_RGB2BGR) if pixel_type == rgb8 else raw
        raise RuntimeError(
            f'PixelFormat kamera belum didukung (0x{pixel_type:08X}). '
            'Didukung otomatis: Mono8, BayerRG/BG/GR/GB8, RGB8Packed, BGR8Packed. '
            'Untuk format 10/12-bit atau packed diperlukan konversi MVS SDK.'
        )

    def close(self):
        if self.cam is not None:
            if self.grabbing:
                try: self.cam.MV_CC_StopGrabbing()
                except Exception: pass
            if self.opened:
                try: self.cam.MV_CC_CloseDevice()
                except Exception: pass
            try: self.cam.MV_CC_DestroyHandle()
            except Exception: pass
        self.grabbing = False
        self.opened = False
        self.cam = None
