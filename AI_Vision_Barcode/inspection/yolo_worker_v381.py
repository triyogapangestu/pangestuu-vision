
class YOLOInspectionWorkerV381:

    def __init__(self, detector, roi_manager, output_manager):
        self.detector = detector
        self.roi_manager = roi_manager
        self.output_manager = output_manager

    def inspect(self, frame, code):

        result = self.detector.detect(frame)

        if not result.get("found"):
            return self.output_manager.save(
                frame, code, "NG"
            )

        roi = self.roi_manager.get_roi()

        if roi:
            cx = result["cx"]
            cy = result["cy"]

            inside = (
                roi["x"] <= cx <= roi["x"]+roi["w"]
                and
                roi["y"] <= cy <= roi["y"]+roi["h"]
            )

            status = "OK" if inside else "NG"

        else:
            status = "NG"

        return self.output_manager.save(
            frame,
            code,
            status
        )
