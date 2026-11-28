
# KALARRA Vision - Production Deployment Package V3

## Production checklist

1. Windows PC
- Windows 10/11 64-bit
- Hikrobot MVS SDK installed
- Camera network fixed IP
- GigE packet size optimized

2. Startup
- Run start_windows.bat
- Verify:
  - MVS SDK READY
  - Camera registered
  - TCP server listening

3. TCP production flow

TCP Client -> TCP Server -> FIFO CODE Queue -> Capture Engine -> Crop ROI -> Save JPG

Filename:
[sequence]_[YYMMDD]_[HHMMSSsss]_[CODE].jpg

4. Before line installation verify:
- Hardware trigger timing
- Exposure
- ROI position
- Object detection tolerance
- Storage permission
- Network reconnect

## Notes

This package preserves the existing Hikrobot capture architecture.
Hardware validation with the actual camera, lens, lighting, trigger PLC and TCP client is required before final line release.
