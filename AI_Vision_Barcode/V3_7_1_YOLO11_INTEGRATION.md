
# V3.7.1 YOLO11 Integration

Configured:
- Ultralytics YOLO11
- Model: C:\projectgresik\model\best.pt
- Target class: label

Detection output:
- bounding box
- confidence
- centroid x/y

Flow:

TCP CODE
 -> FIFO
 -> Hikrobot Capture
 -> YOLO11 Detect label
 -> ROI centroid check
 -> OK/NG save image
