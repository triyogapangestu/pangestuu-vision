
import time
from datetime import datetime
from pathlib import Path
from queue import Empty

class InspectionWorker:
    """
    Production inspection worker:
    TCP FIFO -> Capture -> Detection -> Result
    Camera adapter is injected from existing Hikrobot backend.
    """

    def __init__(self, fifo, camera, roi, config, result_callback=None):
        self.fifo = fifo
        self.camera = camera
        self.roi = roi
        self.config = config
        self.result_callback = result_callback
        self.running = False

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def process_job(self, job):
        code = job["code"]
        rx_time = job["timestamp"]

        if code == "NoRead":
            time.sleep(self.config.get("noread_delay", 100) / 1000)
            frame = self.camera.capture_once()
            return self.save_result(frame, code, rx_time, "NG")

        retry = 0
        max_retry = self.config.get("max_retry", 20)

        while retry < max_retry:
            frame = self.camera.capture_once()

            detected = self.detect_centroid(frame)

            if detected and self.in_roi(detected):
                return self.save_result(frame, code, rx_time, "OK")

            retry += 1
            time.sleep(self.config.get("retry_interval_ms",50)/1000)

        return self.save_result(frame, code, rx_time, "NG")

    def detect_centroid(self, frame):
        # Hook for production detector.
        # Replace with customer inspection algorithm.
        return None

    def in_roi(self, point):
        r = self.roi
        cx, cy = point
        return r["x"] <= cx <= r["x"]+r["w"] and r["y"] <= cy <= r["y"]+r["h"]

    def save_result(self, frame, code, rx_time, result):
        return {
            "result": result,
            "code": code,
            "timestamp": rx_time
        }
