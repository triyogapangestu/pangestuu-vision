
from pathlib import Path
from ultralytics import YOLO

class YOLO11Detector:
    """
    YOLO11 CPU detector for Kalarra production.
    Model classes:
      0: Code
      1: Label
    Target:
      Label
    """

    def __init__(self, model_path=r"C:\projectgresik\model\best.pt",
                 confidence=0.5, target_class="Label"):
        self.model_path = Path(model_path)
        self.confidence = confidence
        self.target_class = target_class
        self.model = None
        self.status = "NOT_LOADED"
        self.error = None

        try:
            if not self.model_path.exists():
                self.error = "MODEL_NOT_FOUND"
                return
            self.model = YOLO(str(self.model_path))
            self.status = "LOADED"
        except Exception as e:
            self.error = str(e)

    def detect(self, frame):
        if self.model is None:
            return {"found": False, "reason": self.error}

        results = self.model.predict(
            frame,
            imgsz=416,
            conf=self.confidence,
            device="cpu",
            verbose=False
        )

        best = None
        for r in results:
            for box in r.boxes:
                cls_id = int(box.cls[0])
                name = self.model.names.get(cls_id, str(cls_id))

                if name.lower() != self.target_class.lower():
                    continue

                x1,y1,x2,y2 = box.xyxy[0].tolist()
                best = {
                    "found": True,
                    "class": name,
                    "class_id": cls_id,
                    "confidence": float(box.conf[0]),
                    "x1": int(x1),
                    "y1": int(y1),
                    "x2": int(x2),
                    "y2": int(y2),
                    "cx": int((x1+x2)/2),
                    "cy": int((y1+y2)/2)
                }

        return best or {"found":False,"reason":"LABEL_NOT_FOUND"}
