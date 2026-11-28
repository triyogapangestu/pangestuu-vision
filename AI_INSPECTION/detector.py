"""
detector.py - Modul untuk deteksi objek menggunakan YOLO
"""

import cv2
import numpy as np
from ultralytics import YOLO
import os

class YOLODetector:
    """Kelas untuk deteksi objek menggunakan YOLO"""
    
    def __init__(self, model_path='yolo11n.pt', device='cpu'):
        """
        Inisialisasi detector
        
        Args:
            model_path (str): Path ke model YOLO (.pt)
            device (str): 'cpu' atau 'cuda' (GPU)
        """
        self.model_path = model_path
        self.device = device
        self.model = None
        self.classes = []
        
        # Load model
        self.load_model()
    
    def load_model(self):
        """Memuat model YOLO"""
        try:
            # Cek apakah file model ada
            if os.path.exists(self.model_path):
                self.model = YOLO(self.model_path)
            else:
                # Jika tidak ada, gunakan model default
                print(f"Model {self.model_path} tidak ditemukan, menggunakan yolo11n.pt")
                self.model = YOLO('yolo11n.pt')
            
            # Set device
            self.model.to(self.device)
            print(f"Model YOLO berhasil dimuat di {self.device}")
            
            # Ambil nama kelas
            if hasattr(self.model, 'names'):
                self.classes = list(self.model.names.values())
            
            return True
            
        except Exception as e:
            print(f"Error memuat model YOLO: {e}")
            return False
    
    def detect(self, image, conf_threshold=0.5):
        """
        Melakukan deteksi objek pada gambar
        
        Args:
            image (np.ndarray): Gambar dalam format BGR (OpenCV)
            conf_threshold (float): Threshold confidence
            
        Returns:
            dict: Hasil deteksi
                - 'detections': List deteksi [x1, y1, x2, y2, conf, class]
                - 'annotated_image': Gambar dengan bounding box
                - 'count': Jumlah deteksi
        """
        if self.model is None:
            self.load_model()
            if self.model is None:
                return {'detections': [], 'annotated_image': image, 'count': 0}
        
        # Jalankan prediksi
        results = self.model(image, conf=conf_threshold, verbose=False)
        
        detections = []
        annotated_img = image.copy()
        
        for result in results:
            boxes = result.boxes
            if boxes is not None:
                for box in boxes:
                    # Koordinat
                    x1, y1, x2, y2 = box.xyxy[0].tolist()
                    confidence = float(box.conf[0])
                    class_id = int(box.cls[0])
                    class_name = self.classes[class_id] if class_id < len(self.classes) else f"class_{class_id}"
                    
                    detections.append({
                        'bbox': [int(x1), int(y1), int(x2), int(y2)],
                        'confidence': confidence,
                        'class_id': class_id,
                        'class_name': class_name
                    })
                    
                    # Gambar bounding box
                    cv2.rectangle(annotated_img, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
                    label = f"{class_name} {confidence:.2f}"
                    cv2.putText(annotated_img, label, (int(x1), int(y1)-10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
        
        return {
            'detections': detections,
            'annotated_image': annotated_img,
            'count': len(detections)
        }
    
    def detect_barcode_region(self, image):
        """
        Mendeteksi area barcode pada gambar
        Menggunakan YOLO untuk mendeteksi area yang mungkin berisi barcode
        
        Args:
            image (np.ndarray): Gambar dalam format BGR
            
        Returns:
            list: Area-area yang terdeteksi
        """
        result = self.detect(image)
        return result['detections']


# ========== Fungsi untuk membaca barcode ==========

def read_barcode(image, bbox=None):
    """
    Membaca barcode dari gambar
    
    Args:
        image (np.ndarray): Gambar dalam format BGR
        bbox (list): [x1, y1, x2, y2] area barcode, jika None gunakan seluruh gambar
        
    Returns:
        list: List hasil pembacaan barcode
    """
    try:
        from pyzbar.pyzbar import decode
        
        # Crop area barcode jika diberikan
        if bbox is not None:
            x1, y1, x2, y2 = bbox
            roi = image[y1:y2, x1:x2]
        else:
            roi = image
        
        # Konversi ke grayscale
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        
        # Baca barcode
        decoded = decode(gray)
        
        results = []
        for code in decoded:
            results.append({
                'data': code.data.decode('utf-8'),
                'type': code.type,
                'bbox': code.rect
            })
        
        return results
        
    except ImportError:
        print("pyzbar tidak terinstal. Install dengan: pip install pyzbar")
        return []
    except Exception as e:
        print(f"Error membaca barcode: {e}")
        return []


# ========== Fungsi Deteksi Cacat (Contoh) ==========

def detect_defects(image, template_path=None):
    """
    Mendeteksi cacat pada kemasan/botol
    Menggunakan SSIM (Structural Similarity Index) untuk membandingkan dengan template
    
    Args:
        image (np.ndarray): Gambar yang akan diperiksa
        template_path (str): Path ke gambar template (produk sempurna)
        
    Returns:
        dict: Hasil deteksi cacat
    """
    if template_path is None:
        return {'has_defect': False, 'message': 'Template tidak disediakan'}
    
    try:
        from skimage.metrics import structural_similarity as ssim
        
        # Load template
        template = cv2.imread(template_path)
        if template is None:
            return {'has_defect': False, 'message': 'Template tidak bisa dimuat'}
        
        # Resize ke ukuran yang sama
        h, w = image.shape[:2]
        template = cv2.resize(template, (w, h))
        
        # Konversi ke grayscale
        gray_img = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        gray_temp = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
        
        # Hitung SSIM
        score, diff = ssim(gray_img, gray_temp, full=True)
        diff = (diff * 255).astype(np.uint8)
        
        # Threshold untuk mendeteksi area cacat
        thresh = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY_INV)[1]
        defect_area = np.sum(thresh == 255) / (h * w)
        
        has_defect = defect_area > 0.1  # Jika lebih dari 10% area berbeda
        
        return {
            'has_defect': has_defect,
            'similarity_score': float(score),
            'defect_area_percent': float(defect_area * 100),
            'diff_image': diff
        }
        
    except ImportError:
        print("skimage tidak terinstal. Install dengan: pip install scikit-image")
        return {'has_defect': False, 'message': 'skimage tidak terinstal'}
    except Exception as e:
        print(f"Error mendeteksi cacat: {e}")
        return {'has_defect': False, 'message': str(e)}