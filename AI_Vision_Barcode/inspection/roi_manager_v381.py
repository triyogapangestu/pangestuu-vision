
class ROIManagerV381:
    """
    ROI manager separated from visualization.
    Live image refresh must not overwrite ROI drawing state.
    """

    def __init__(self):
        self.roi = None
        self.locked = False

    def set_roi(self, x, y, w, h):
        if w <= 0 or h <= 0:
            return False
        self.roi = {
            "x": int(x),
            "y": int(y),
            "w": int(w),
            "h": int(h)
        }
        return True

    def get_roi(self):
        return self.roi
