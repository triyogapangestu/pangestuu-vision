
import cv2

class QRLabelDetector:
    """
    V3.7 QR/Label Detection Engine.
    Provides QR decoding and label position analysis hook.
    """

    def __init__(self):
        self.detector = cv2.QRCodeDetector()

    def detect(self, frame):
        if frame is None:
            return {
                "found": False,
                "reason": "NO_IMAGE"
            }

        data, points, _ = self.detector.detectAndDecode(frame)

        if points is None:
            return {
                "found": False,
                "reason": "QR_NOT_FOUND"
            }

        pts = points[0]
        cx = float(sum(p[0] for p in pts) / 4)
        cy = float(sum(p[1] for p in pts) / 4)

        return {
            "found": True,
            "code": data,
            "cx": cx,
            "cy": cy,
            "points": pts.tolist()
        }
