"""Daftarkan kamera HIKROBOT via Python: python register_camera.py SERIAL 'CAMERA 02'"""
import sys
from app import db, mutex, persist, DEFAULTS, find_cam
from camera_backend import discover
import copy


def register_camera(serial, name):
    devices = discover()
    dev = next((d for d in devices if d['serial'] == serial), None)
    if dev is None: raise ValueError('Serial kamera tidak ditemukan dalam MVS SDK scan')
    with mutex:
        if find_cam(serial): raise ValueError('Kamera sudah terdaftar')
        if len(db['cameras']) >= 8: raise ValueError('Maksimal 8 kamera')
        db['cameras'].append({**dev, 'name': name, 'settings': copy.deepcopy(DEFAULTS)})
        if not db.get('selected'): db['selected'] = serial
        persist()
    return dev


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print('Usage: python register_camera.py SERIAL "CAMERA 02"')
        sys.exit(2)
    print('Registered:', register_camera(sys.argv[1], sys.argv[2]))
