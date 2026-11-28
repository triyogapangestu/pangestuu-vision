
class ProductionDashboard:

    def __init__(self):
        self.state = {
            "tcp":"DISCONNECTED",
            "code":"",
            "yolo":"IDLE",
            "confidence":0,
            "result":"",
            "total":0,
            "ok":0,
            "ng":0,
            "noread":0
        }

    def update(self, data):
        self.state.update(data)

    def get(self):
        return self.state
