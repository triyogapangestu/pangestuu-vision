
def crop_expand(frame, bbox, horizontal=50, vertical=50):
    h,w = frame.shape[:2]

    x1=max(0, bbox["x1"]-horizontal)
    y1=max(0, bbox["y1"]-vertical)
    x2=min(w, bbox["x2"]+horizontal)
    y2=min(h, bbox["y2"]+vertical)

    return frame[y1:y2, x1:x2]
