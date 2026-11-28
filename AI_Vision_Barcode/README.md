# KALARRA Vision Camera Control v2.1 — Auto Pixel Format

Flask web application for HIKROBOT cameras (Windows + MVS SDK). Flat industrial UI, sidebar pages, and simultaneous preview of up to 8 registered cameras.

## Install

1. Install HIKROBOT MVS SDK, verify the cameras work in MVS, then **close MVS** (it can lock the device).
2. Open PowerShell in the extracted `kalarra_vision` folder.
3. `python -m pip install -r requirements.txt`
4. `python app.py`
5. Open `http://127.0.0.1:5000`.

If MVS Python wrapper is not in its standard location, set `MVS_PYTHON_PATH` to the folder containing `MvCameraControl_class.py`.

## Features

- Dashboard: dynamic grid for 1 to 8 cameras, simultaneously running; click expand icon to focus one.
- Device Camera: scan, add by serial number, select, start/stop and remove.
- Trigger Settings: Software Trigger interval in seconds with **three decimal places** (0.001–3600), or Hardware Trigger via selected camera input line.
- Image Settings: Exposure, Gain, Gamma (optional if camera supports it), rotation.
- Image Storage: folder, JPG/PNG/BMP, auto/manual save. Each camera saves into a separate subfolder based on serial number.
- System Logs: camera events and errors.
- Start All / Stop All: operate all registered cameras; each camera has its own capture thread.
- `static/logo.png`: add the KALARRA logo here; it will display automatically.

## Register camera from Python

Close the Flask process first (avoid two processes modifying the same config file), then run:

`python register_camera.py YOUR_REAL_SERIAL "CAMERA 02"`

Or import `register_camera` from `register_camera.py` in your own Python script. The camera must be detected by MVS at registration time. Restart Flask to see the new device.

## Important technical notes

- **Timing resolution is not timing guarantee.** Windows/Python software trigger is not deterministic at 1 ms; the camera's exposure, frame rate, transport, and host load limit the actual rate. Use external hardware triggering for strict millisecond timing.
- **8-camera preview requires adequate GigE bandwidth** and suitable NIC/switch/network architecture. Start with one camera, then add cameras incrementally.
- **Auto Pixel Format:** does not force RGB8. Reads `enPixelType` for each acquired frame and automatically converts BayerRG8/BayerBG8/BayerGR8/BayerGB8, RGB8Packed, BGR8Packed and Mono8 for display/storage. Other formats (e.g. 10/12-bit packed, YUV) produce a clear unsupported-format error and need an additional MVS SDK conversion path.
- Camera GenICam feature support and ranges vary by model. Gamma and hardware line/edge controls may be unavailable on some devices.
- **Verify electrical levels and camera pinout** before connecting sensors/PLC. Do not connect 24V directly unless the camera manual explicitly allows it.
- `Browse` opens a folder dialog on the **Windows machine running Flask**, not on remote clients.
- Flask server is bound to `127.0.0.1` by default and does not implement user authentication; do not expose directly to an untrusted network.
- This release was syntax-checked but **not physically tested** with the user's HIKROBOT cameras; validate on-site before production use.

## Existing v1 users

Back up `data/config.json` and any capture folders. This release reads v1 camera configurations and upgrades missing fields in memory. Stop v1 before starting v2 (both use port 5000).

## v2.1 update / pembaruan

Camera 02 with BayerRG8 should now work without modifying PixelFormat in MVS. Camera 01 retains its own native format. Each camera is decoded separately. This patch does not alter the Flask UI, database, or trigger logic. Stop Flask before replacing files; preserve `data/config.json` and capture folders. If a camera still fails, send the exact new System Logs message.
