"""
utils.py - Fungsi utilitas untuk konversi gambar dan helper
"""

import cv2
import numpy as np
import base64
from io import BytesIO
from PIL import Image

def numpy_to_base64(image):
    """
    Mengkonversi numpy array (OpenCV) ke base64 string untuk dikirim ke frontend
    
    Args:
        image (np.ndarray): Gambar dalam format BGR
        
    Returns:
        str: Base64 string
    """
    # Konversi BGR ke RGB
    if len(image.shape) == 3:
        image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    else:
        image_rgb = image
    
    # Ubah ke PIL Image
    pil_img = Image.fromarray(image_rgb)
    
    # Simpan ke buffer
    buffer = BytesIO()
    pil_img.save(buffer, format='JPEG', quality=85)
    
    # Encode ke base64
    img_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
    
    return img_base64

def base64_to_numpy(base64_str):
    """
    Mengkonversi base64 string ke numpy array (OpenCV)
    
    Args:
        base64_str (str): Base64 string gambar
        
    Returns:
        np.ndarray: Gambar dalam format BGR
    """
    # Decode base64
    img_data = base64.b64decode(base64_str)
    
    # Ubah ke numpy array
    nparr = np.frombuffer(img_data, np.uint8)
    
    # Decode sebagai gambar
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    
    return img

def get_device_info():
    """
    Mendapatkan informasi device untuk logging
    
    Returns:
        dict: Informasi CPU, RAM, dll.
    """
    import platform
    import psutil
    
    info = {
        'os': platform.system(),
        'os_version': platform.version(),
        'processor': platform.processor(),
        'cpu_cores': psutil.cpu_count(),
        'ram_gb': round(psutil.virtual_memory().total / (1024**3), 2)
    }
    
    return info

def log_message(msg, level='INFO'):
    """
    Logging dengan timestamp
    
    Args:
        msg (str): Pesan
        level (str): Level log (INFO, WARNING, ERROR)
    """
    from datetime import datetime
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print(f"[{timestamp}] [{level}] {msg}")

def save_debug_image(image, filename):
    """
    Menyimpan gambar untuk debugging
    
    Args:
        image (np.ndarray): Gambar
        filename (str): Nama file
    """
    try:
        cv2.imwrite(f"debug_{filename}.jpg", image)
        print(f"Debug image saved: debug_{filename}.jpg")
    except Exception as e:
        print(f"Error saving debug image: {e}")