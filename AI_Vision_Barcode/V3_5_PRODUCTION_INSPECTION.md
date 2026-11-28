
# V3.5 Production Inspection Engine

Added:
- TCP FIFO inspection workflow
- OK/NG result manager
- retry capture concept
- timeout handling
- daily production folder configuration
- centroid detection hook

Flow:

TCP CODE -> FIFO -> Inspection Worker -> ROI Detection -> Result Save

Note:
The detector hook must be connected to the actual customer inspection algorithm.
