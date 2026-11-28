
V3.8.3 Full Integration Patch

Fixed based on actual model.names:
{0:'Code',1:'Label'}

Changes:
- YOLO target class changed to Label
- CPU inference mode
- bbox and centroid output
- crop expansion module
- output manager module

Flow:
TCP -> FIFO -> Hikrobot -> YOLO11 Label -> ROI -> Crop -> Save
