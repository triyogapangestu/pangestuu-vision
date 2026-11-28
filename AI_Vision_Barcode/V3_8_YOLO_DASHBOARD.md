
# V3.8 YOLO Dashboard Production

Added:
- YOLO bounding box visualization
- confidence display
- centroid display
- ROI overlay hook
- production dashboard state

Flow:

TCP -> FIFO -> Capture -> YOLO11 -> ROI Check -> Result -> Dashboard
