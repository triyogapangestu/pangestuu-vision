# ROI API hardening patch
# Provides stable JSON responses for ROI service.
from flask import jsonify, request
import os, json

ROI_FILE = os.path.join("data","roi.json")

def load_roi():
    os.makedirs("data", exist_ok=True)
    if not os.path.exists(ROI_FILE):
        return {}
    try:
        with open(ROI_FILE,"r") as f:
            return json.load(f)
    except Exception:
        return {}

def save_roi(data):
    os.makedirs("data", exist_ok=True)
    with open(ROI_FILE,"w") as f:
        json.dump(data,f,indent=2)

def get_roi():
    return jsonify({"success":True,"roi":load_roi()})

def post_roi():
    data=request.get_json(silent=True) or {}
    save_roi(data)
    return jsonify({"success":True,"roi":data})

def delete_roi():
    save_roi({})
    return jsonify({"success":True})
