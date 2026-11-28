
class ProductionCounter:

    def __init__(self):
        self.total = 0
        self.ok = 0
        self.ng = 0
        self.noread = 0

    def update(self, result):
        self.total += 1

        if result == "OK":
            self.ok += 1
        elif result == "NoRead":
            self.noread += 1
        else:
            self.ng += 1

    def status(self):
        return {
            "total": self.total,
            "ok": self.ok,
            "ng": self.ng,
            "noread": self.noread
        }
