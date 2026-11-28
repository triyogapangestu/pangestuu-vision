
# V3.6 Object Detection Integration

Added:
- Object detector module
- Centroid calculation
- ROI position validation hook
- OK/NG result saving

Inspection flow:

TCP CODE
 -> FIFO
 -> Capture
 -> Detect Object
 -> Calculate Centroid
 -> Check ROI
 -> Save OK/NG

Detection module can be replaced with:
- QR detection
- template matching
- AI model
- barcode inspection
