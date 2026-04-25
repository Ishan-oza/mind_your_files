# FileMind — Team Compatibility Review
**Date:** April 25, 2026  
**Project:** FileMind (File Organization System)  
**Reviewer:** Person C (Categorizer & Main Integration)



## 🎯 Executive Summary

Your code is **well-structured for team collaboration**, with clear interfaces and expected dependencies documented. However, there are several **critical module interfaces** that must be implemented correctly by your teammates to avoid integration failures.

---

## 📦 Required External Modules (What Your Friends Must Deliver)

### 1. **`models/offline.py`** — Offline AI Models (Person B)
Your `categorizer.py` imports these functions. Must implement:

```python
from models.offline import (

    generate_text,              # ✅ REQUIRED
    generate_with_image,        # ✅ REQUIRED  
    check_ollama_running,       # ✅ REQUIRED
    OfflineModelError,          # ✅ REQUIRED (Exception class)
)
```

**Function Signatures Expected:**
```python
def generate_text(model_name: str, prompt: str) -> str:
    """
    Call a local Ollama text model.
    
    Args:
        model_name: e.g., "phi3:mini"
        prompt: Text prompt to send to the model
    
    Returns:
        Model's text response
        
    Raises:
        OfflineModelError: If Ollama is down or model not found
    """
    pass

def generate_with_image(model_name: str, prompt: str, file_path: str | Path) -> str:
    """
    Call a local Ollama vision model.
    
    Args:
        model_name: Vision model (e.g., "llava")
        prompt: Task description
        file_path: Path to image file
    
    Returns:
        Model's description of the image
        
    Raises:
        OfflineModelError: On any failure
    """
    pass

def check_ollama_running() -> bool:
    """Check if Ollama service is accessible."""
    pass
```

---

### 2. **`models/online.py`** — Online AI Models (Person B)
Your `categorizer.py` also needs:

```python
from models.online import (
    categorize_text as online_categorize_text,     # ✅ REQUIRED
    categorize_image as online_categorize_image,   # ✅ REQUIRED
    OnlineModelError,                              # ✅ REQUIRED (Exception class)
)
```

**Function Signatures Expected:**
```python
def categorize_text(text: str, categories: list[str]) -> str:
    """
    Use Claude API to categorize text.
    
    Args:
        text: File content/OCR text
        categories: List of valid category names
    
    Returns:
        One of the category names, or "Uncategorized" on error
    """
    pass

def categorize_image(file_path: str | Path, categories: list[str]) -> str:
    """
    Use Claude API's vision to categorize an image.
    
    Args:
        file_path: Path to image file
        categories: List of valid category names
    
    Returns:
        One of the category names, or "Uncategorized" on error
    """
    pass
```

---

### 3. **`utils/config.py`** — Configuration (Person A)
Your `categorizer.py` and `main.py` both depend on this:

```python
from utils.config import Config
```

**Class Interface Expected:**
```python
class Config:
    def __init__(self):
        """Load configuration from config file or defaults."""
        pass
    
    def get_categories(self) -> list[str]:
        """Return list of valid category names.
        
        Example: ["invoice", "resume", "documents", "receipt", "report"]
        """
        pass
    
    def get(self, key: str, default=None):
        """Get config value by dot-notation key.
        
        Examples:
            config.get("offline.text_model")   # → "phi3:mini"
            config.get("offline.vision_model")  # → "llava"
            config.get("watch_folder")          # → "/path/to/watch"
            config.get("auto_start")            # → True/False
        """
        pass
```

**Critical Config Keys Your Code Expects:**
- `offline.text_model` — Ollama text model name (e.g., `"phi3:mini"`)
- `offline.vision_model` — Ollama vision model (e.g., `"llava"`)
- `watch_folder` — Directory to monitor for files
- `auto_start` — Whether to auto-start watching on launch
- Categories list (returned by `get_categories()`)

---

### 4. **`utils/platform.py`** — Platform Utilities (Person D or similar)
Your `main.py` needs:

```python
from utils.platform import get_tesseract_path
```

**Function Signature Expected:**
```python
def get_tesseract_path() -> str | None:
    """
    Find Tesseract OCR executable on the system.
    
    Returns:
        Absolute path to tesseract.exe (Windows) or tesseract (Linux/Mac)
        None if not found on PATH
    """
    pass
```

---

### 5. **`db/tracker.py`** — Database Tracker (Person A)
Your `main.py` initializes:

```python
from db.tracker import FileTracker
```

**Class Interface Expected:**
```python
class FileTracker:
    def __init__(self):
        """Initialize database connection. Should create DB file if missing."""
        pass
    
    # Other methods not yet called by main.py, but likely needed by other modules:
    # - log_file()
    # - get_file_history()
    # - etc.
```

---

### 6. **`gui/main_window.py`** — GUI (Person E or similar)
Your `main.py` launches:

```python
from gui.main_window import MainWindow
```

**Class Interface Expected:**
```python
class MainWindow:
    def __init__(self):
        """Initialize the Tkinter/Qt main window."""
        pass
    
    def after(self, delay_ms: int, callback: callable):
        """Schedule a callback after delay (milliseconds).
        
        Used for auto-start after 1000ms.
        """
        pass
    
    def start_service(self):
        """Start the file watcher service."""
        pass
    
    def mainloop(self):
        """Enter event loop (blocks until window closed)."""
        pass
    
    def on_close(self):
        """Cleanup on app shutdown."""
        pass
```

---

## 📋 Data Contracts (Important!)

### OCR Result Format (from OCR module to Categorizer)
Your `categorizer.py` expects OCR to return a **dict** with this exact structure:

```python
ocr_result = {
    "content_type": "text" | "image" | "unsupported",
    "text": "extracted text content here (may be empty)",
    "needs_vision": True | False,  # True = image with no extractable text
    "error": None | "error message"
}
```

**Important:** If `content_type` is `"unsupported"`, categorize will immediately return `"Uncategorized"`.

---

## ✅ Compatibility Checklist

Use this to coordinate with your team:

- [ ] **Person A** — Implement `utils/config.py` with all required config keys
- [ ] **Person A** — Implement `db/tracker.py` with `FileTracker` class
- [ ] **Person B** — Implement `models/offline.py` with Ollama integration
- [ ] **Person B** — Implement `models/online.py` with Claude API integration
- [ ] **Person D/E** — Implement `utils/platform.py` with Tesseract detection
- [ ] **Person E/etc** — Implement `gui/main_window.py` with Tkinter/Qt GUI
- [ ] **Your Code** — `categorizer.py` & `main.py` (✅ Ready to integrate)
- [ ] **Test** — Run `integration_test.py` after each module is delivered

---

## 🚨 Critical Integration Points

### **Must Work Together:**
1. **Config → Categorizer:** Config must provide valid categories & model names, or categorization fails silently
2. **OCR → Categorizer:** OCR dict structure must match exactly, or categorizer may crash
3. **GUI → Main:** MainWindow must be Tkinter/Qt compatible and support `.after()` scheduling

### **Error Handling:**
- All external modules should raise their custom exceptions (`OfflineModelError`, `OnlineModelError`)
- `main.py` logs all startup stages — check logs at `~/.filemind/filemind.log` for debugging
- If Tesseract is missing, OCR for images won't work (but app still launches)

---

## 📊 Test Coverage

Your integration test suite can now test:

✅ **Offline categorization** (text & image)  
✅ **Online categorization** (text & image)  
✅ **Unknown label fallback**  
✅ **Error handling** (OCR failures, missing config)  
✅ **Main app startup** with or without auto-start  

**To run tests locally:**
```bash
python integration_test.py -v
```

---

## 🔧 Suggested Implementation Order

1. **Start with `utils/config.py`** — Everything depends on it
2. **Then `models/offline.py` & `models/online.py`** — Categorizer needs them
3. **Then `utils/platform.py`** — Needed by main.py
4. **Then `db/tracker.py`** — Main.py initializes it
5. **Finally `gui/main_window.py`** — Full app integration
6. **Run integration tests** after each module

---

## 📞 Contact Points & Questions to Ask Your Team

- **Person A:** "Does Config support dot-notation keys like `offline.text_model`?"
- **Person B:** "What's the exact format for Ollama model names?"
- **Person B:** "Should online models use exact category names, or should I do fuzzy matching?"
- **Person D/E:** "Does Tesseract need to be in PATH or can we specify a custom location?"
- **Person E:** "Does MainWindow need to support scheduling with `.after()` in milliseconds?"

---

## ✨ Your Code Status

**Person C (You):**
- ✅ Categorizer logic is solid and handles edge cases well
- ✅ Main.py startup sequence is clean and logs each step
- ✅ Integration tests are adaptive (work with both old & new APIs)
- ✅ Error handling is graceful (returns defaults on failure)

**Recommendation:** Share this report with your team **before** they start implementing. This will save you from painful refactoring later!




