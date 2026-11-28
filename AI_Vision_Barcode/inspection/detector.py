
import cv2

class ObjectDetector:
    """
    V3.6 Object Detection Integration
    Basic contour/blob detector hook.
    Can be replaced with AI/template/barcode detector.
    """

    def __init__(self, min_area=100):
        self.min_area = min_area

    def detect(self, frame):
        if frame is None:
            return None

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (5,5), 0)
        _, th = cv2.threshold(
            blur, 0, 255,
            cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
        )

        contours, _ = cv2.findContours(
            th,
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE
        )

        best = None
        max_area = 0

        for c in contours:
            area = cv2.contourArea(c)
            if area > self.min_area and area > max_area:
                x,y,w,h = cv2.boundingRect(c)
                max_area = area
                best = {
                    "x":x,
                    "y":y,
                    "w":w,
                    "h":h,
                    "cx":x+w/2,
                    "cy":y+h/2,
                    "area":area
                }

        return best
