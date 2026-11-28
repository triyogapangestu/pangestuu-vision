
from datetime import datetime
from pathlib import Path
import cv2

class ResultManager:

    def __init__(self, base_folder="D:/KalarraData"):
        self.base = Path(base_folder)

    def save(self, frame, code, result, timestamp=None):
        date_folder = datetime.now().strftime("%Y%m%d")
        folder = self.base / date_folder / result
        folder.mkdir(parents=True, exist_ok=True)

        if timestamp is None:
            timestamp = datetime.now()

        name = (
            f"{timestamp.strftime('%H%M%S%f')[:9]}"
            f"_{code}.jpg"
        )

        path = folder / name
        if frame is not None:
            cv2.imwrite(str(path), frame)

        return str(path)
