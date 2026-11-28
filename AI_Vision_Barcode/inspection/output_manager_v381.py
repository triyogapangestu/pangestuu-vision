
from pathlib import Path
from datetime import datetime
import cv2

class OutputManagerV381:

    def __init__(self, folder):
        self.folder = Path(folder)

    def save(self, frame, code, result):
        day = datetime.now().strftime("%Y%m%d")
        target = self.folder / day / result
        target.mkdir(parents=True, exist_ok=True)

        name = datetime.now().strftime(
            "%H%M%S%f"
        )[:9] + "_" + str(code) + ".jpg"

        path = target / name

        if frame is not None:
            cv2.imwrite(str(path), frame)

        return str(path)
