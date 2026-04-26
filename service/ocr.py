import os
import sys
import platform
import subprocess
import logging
from pathlib import Path

import cv2
import pandas as pd
import pdfplumber
import docx
import pptx
import pytesseract
from PIL import Image
import numpy as np
import json

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def _set_tesseract_path():
    sys_name = platform.system()
    if sys_name == "Linux":
        paths_to_check = [
            "/usr/bin/tesseract",
            "/usr/local/bin/tesseract",
        ]
        
        found = False
        for p in paths_to_check:
            if os.path.exists(p):
                pytesseract.pytesseract.tesseract_cmd = p
                logger.info(f"Tesseract found at: {p}")
                found = True
                break
                
        if not found:
            try:
                output = subprocess.check_output(["which", "tesseract"], text=True).strip()
                if output and os.path.exists(output):
                    pytesseract.pytesseract.tesseract_cmd = output
                    logger.info(f"Tesseract found via which at: {output}")
                    found = True
            except subprocess.CalledProcessError:
                pass
                
        if not found:
            logger.warning("Tesseract not found on Linux in specified paths or via which.")
            
    elif sys_name == "Windows":
        win_path = "C:/Program Files/Tesseract-OCR/tesseract.exe"
        if os.path.exists(win_path):
            pytesseract.pytesseract.tesseract_cmd = win_path
            logger.info(f"Tesseract found at: {win_path}")
        else:
            logger.warning(f"Tesseract not found at {win_path} on Windows.")

# Call at module level (runs on import)
_set_tesseract_path()

def _read_text_file(path: Path) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()

def _read_pdf(path: Path) -> str:
    text_pages = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_pages.append(page_text)
    return "\n".join(text_pages)

def _read_docx(path: Path) -> str:
    doc = docx.Document(path)
    return "\n".join([p.text for p in doc.paragraphs])

def _read_pptx(path: Path) -> str:
    prs = pptx.Presentation(path)
    text_runs = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if hasattr(shape, "text"):
                text_runs.append(shape.text)
    return "\n".join(text_runs)

def _read_spreadsheet(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".csv":
        df = pd.read_csv(path, nrows=500)
    else:
        df = pd.read_excel(path, nrows=500)
    return df.to_string(index=False)

def _preprocess_image(path: Path) -> Image.Image:
    img = Image.open(path)
    img_gray = img.convert('L')
    gray = np.array(img_gray)
    
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    
    contours, _ = cv2.findContours(thresh, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    
    if contours:
        all_pts = np.vstack(contours)
        rect = cv2.minAreaRect(all_pts)
        angle = rect[-1]
        
        # Normalize angle to range [-45, 45] to determine actual skew
        if angle > 45:
            angle -= 90
        elif angle < -45:
            angle += 90
            
        if abs(angle) > 0.5:
            (h, w) = gray.shape[:2]
            center = (w // 2, h // 2)
            M = cv2.getRotationMatrix2D(center, angle, 1.0)
            gray = cv2.warpAffine(gray, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            
    return Image.fromarray(gray)

def _read_image(path: Path) -> dict:
    processed_img = _preprocess_image(path)
    text = pytesseract.image_to_string(processed_img)
    
    non_ws_count = sum(1 for c in text if not c.isspace())
    
    if non_ws_count >= 50:
        return {
            "content_type": "image",
            "text": text,
            "needs_vision": False,
            "error": None
        }
    else:
        return {
            "content_type": "image",
            "text": "",
            "needs_vision": True,
            "error": None
        }

def extract(file_path: str | Path) -> dict:
    try:
        path = Path(file_path)
        if not path.exists():
            return {
                "content_type": "unsupported",
                "text": "",
                "needs_vision": False,
                "error": "File does not exist"
            }
            
        ext = path.suffix.lower()
        
        text_exts = {".txt", ".md", ".log", ".py", ".json", ".xml", ".html"}
        sheet_exts = {".xlsx", ".xls", ".csv"}
        image_exts = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"}
        pptx_exts = {".ppt", ".pptx"}
        
        if ext in text_exts:
            return {
                "content_type": "text",
                "text": _read_text_file(path),
                "needs_vision": False,
                "error": None
            }
        elif ext == ".pdf":
            return {
                "content_type": "text",
                "text": _read_pdf(path),
                "needs_vision": False,
                "error": None
            }
        elif ext == ".docx":
            return {
                "content_type": "text",
                "text": _read_docx(path),
                "needs_vision": False,
                "error": None
            }
        elif ext in pptx_exts:
            return {
                "content_type": "text",
                "text": _read_pptx(path),
                "needs_vision": False,
                "error": None
            }
        elif ext in sheet_exts:
            return {
                "content_type": "text",
                "text": _read_spreadsheet(path),
                "needs_vision": False,
                "error": None
            }
        elif ext in image_exts:
            return _read_image(path)
        else:
            return {
                "content_type": "unsupported",
                "text": "",
                "needs_vision": False,
                "error": None
            }
            
    except Exception as e:
        logger.error(f"Error extracting {file_path}: {e}")
        return {
            "content_type": "unsupported",
            "text": "",
            "needs_vision": False,
            "error": str(e)
        }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python service/ocr.py /path/to/file")
        sys.exit(1)
    result = extract(sys.argv[1])
    print(json.dumps(result, indent=2))
