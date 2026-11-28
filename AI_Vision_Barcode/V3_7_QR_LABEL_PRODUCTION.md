
# V3.7 QR Label Detection + Production Analysis

Features:
- QR/label detection engine
- Centroid position checking
- Production OK/NG/NoRead counter
- NG reason classification

Flow:

TCP CODE
 -> FIFO
 -> Capture
 -> QR Detection
 -> Position Check
 -> OK/NG
 -> Save Image
 -> Update Counter
