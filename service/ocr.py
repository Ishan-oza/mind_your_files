from pathlib import Path
import os
import platform
import subprocess
import logging
import pytesseract
from PIL import Image
import cv2
import pdfplumber
import docx
import pandas as pd
import sys


logger = logging.getLogger(__name__)


TEXT_EXTENSIONS = {".txt", ".md", ".log", ".py", ".json", ".xml", ".html"}
PDF_EXTENSIONS = {".pdf"}
DOCX_EXTENSIONS = {".docx"}
SPREADSHEET_EXTENSIONS = {".xlsx", ".xls", ".csv"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"}


def _build_result(content_type: str, text: str, needs_vision: bool, error: str | None):
    return {
        "content_type": content_type,
        "text": text,
        "needs_vision": needs_vision,
        "error": error,
    }


def _set_tesseract_path():
    system_name = platform.system()
    tesseract_path = None

    if system_name == "Linux":
        linux_candidates = ["/usr/bin/tesseract", "/usr/local/bin/tesseract"]
        for candidate in linux_candidates:
            if Path(candidate).exists():
                tesseract_path = candidate
                break

        if tesseract_path is None:
            try:
                result = subprocess.run(
                    ["which", "tesseract"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                which_path = result.stdout.strip()
                if which_path and Path(which_path).exists():
                    tesseract_path = which_path
            except Exception as exc:
                logger.warning("Failed to run 'which tesseract': %s", exc)

    elif system_name == "Windows":
        windows_candidate = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
        if windows_candidate.exists():
            tesseract_path = str(windows_candidate)
        else:
            logger.warning("Tesseract not found at expected Windows path: %s", windows_candidate)
    else:
        # Keep behavior explicit for non-Linux, non-Windows systems.
        logger.warning("Unsupported platform for explicit Tesseract lookup: %s", system_name)

    if tesseract_path:
        pytesseract.pytesseract.tesseract_cmd = tesseract_path
        logger.info("Using Tesseract binary at: %s", tesseract_path)
    else:
        logger.warning("Tesseract binary not found; OCR may fail.")


def _read_text_file(path: Path) -> str:
    with path.open("r", encoding="utf-8", errors="ignore") as handle:
        return handle.read()


def _read_pdf(path: Path) -> str:
    pages_text = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            pages_text.append(page.extract_text() or "")
    return "\n".join(pages_text)


def _read_docx(path: Path) -> str:
    document = docx.Document(path)
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def _read_spreadsheet(path: Path) -> str:
    if path.suffix.lower() == ".csv":
        dataframe = pd.read_csv(path)
    else:
        dataframe = pd.read_excel(path)
    return dataframe.head(500).to_string(index=False)


def _preprocess_image(path: Path):
    with Image.open(path) as img:
        gray = img.convert("L")
        image_for_cv = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if image_for_cv is None:
            # Fallback to PIL grayscale if OpenCV cannot decode the file.
            image_for_cv = cv2.cvtColor(cv2.imread(str(path), cv2.IMREAD_COLOR), cv2.COLOR_BGR2GRAY)
            if image_for_cv is None:
                raise ValueError(f"Unable to load image for preprocessing: {path}")

    _, thresh = cv2.threshold(
        image_for_cv, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )

    contours_data = cv2.findContours(
        cv2.bitwise_not(thresh), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
    )
    contours = contours_data[0] if len(contours_data) == 2 else contours_data[1]

    angle = 0.0
    if contours:
        largest_contour = max(contours, key=cv2.contourArea)
        rect = cv2.minAreaRect(largest_contour)
        angle = rect[-1]
        if angle < -45:
            angle = 90 + angle
        elif angle > 45:
            angle = angle - 90

    corrected = thresh
    if abs(angle) > 0.5:
        height, width = thresh.shape[:2]
        center = (width // 2, height // 2)
        rotation_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        corrected = cv2.warpAffine(
            thresh,
            rotation_matrix,
            (width, height),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )

    return Image.fromarray(corrected)


def _read_image(path: Path) -> dict:
    processed_image = _preprocess_image(path)
    text = pytesseract.image_to_string(processed_image)
    non_whitespace_chars = sum(1 for char in text if not char.isspace())
    if non_whitespace_chars >= 50:
        return _build_result("image", text, False, None)
    return _build_result("image", "", True, None)


def extract(file_path: str | Path) -> dict:
    try:
        path = Path(file_path)
        if not path.exists():
            return _build_result("unsupported", "", False, f"File does not exist: {path}")

        suffix = path.suffix.lower()

        if suffix in TEXT_EXTENSIONS:
            text = _read_text_file(path)
            return _build_result("text", text, False, None)

        if suffix in PDF_EXTENSIONS:
            text = _read_pdf(path)
            return _build_result("text", text, False, None)

        if suffix in DOCX_EXTENSIONS:
            text = _read_docx(path)
            return _build_result("text", text, False, None)

        if suffix in SPREADSHEET_EXTENSIONS:
            text = _read_spreadsheet(path)
            return _build_result("text", text, False, None)

        if suffix in IMAGE_EXTENSIONS:
            return _read_image(path)

        return _build_result("unsupported", "", False, None)
    except Exception as exc:
        logger.exception("Failed to extract content from '%s': %s", file_path, exc)
        return _build_result("unsupported", "", False, str(exc))


_set_tesseract_path()


if __name__ == "__main__":
    import json

    if len(sys.argv) < 2:
        print("Usage: python service/ocr.py /path/to/file")
        sys.exit(1)
    result = extract(sys.argv[1])
    print(json.dumps(result, indent=2))
