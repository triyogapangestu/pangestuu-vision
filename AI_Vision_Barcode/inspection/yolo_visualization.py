
import cv2

def draw_yolo_result(frame, detection, roi=None):
    """
    Draw YOLO result annotation.
    """
    if frame is None or not detection:
        return frame

    if detection.get("found"):
        x1 = int(detection["x1"])
        y1 = int(detection["y1"])
        x2 = int(detection["x2"])
        y2 = int(detection["y2"])

        cv2.rectangle(frame, (x1,y1), (x2,y2), (0,255,0), 2)

        text = f'{detection.get("class","")} {detection.get("confidence",0):.2f}'
        cv2.putText(
            frame,
            text,
            (x1, max(20,y1-10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0,255,0),
            2
        )

        cx = int(detection.get("cx",0))
        cy = int(detection.get("cy",0))
        cv2.circle(frame,(cx,cy),5,(0,0,255),-1)

    if roi:
        cv2.rectangle(
            frame,
            (roi["x"], roi["y"]),
            (roi["x"]+roi["w"], roi["y"]+roi["h"]),
            (255,0,0),
            2
        )

    return frame
