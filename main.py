# ── Logging must be set up FIRST ──────────────
import logging
import os
import platform
from pathlib import Path

def _setup_logging():
    if platform.system() == "Windows":
        log_dir = Path(
            os.environ.get("APPDATA", 
            Path.home())) / ".filemind"
    else:
        log_dir = Path.home() / ".filemind"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "filemind.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] "
               "%(module)s - %(message)s",
        handlers=[
            logging.FileHandler(
                log_file, encoding="utf-8"),
            logging.StreamHandler()
        ]
    )

_setup_logging()
logger = logging.getLogger(__name__)

# ── All other imports AFTER logging ───────────
import signal  # noqa: E402
import customtkinter as ctk  # noqa: E402

from utils.config import get_config  # noqa: E402
from utils.platform import get_tesseract_path  # noqa: E402
from db.tracker import FileTracker  # noqa: E402
from models.offline import start_ollama_server  # noqa: E402
from gui.main_window import MainWindow  # noqa: E402

# ── Startup checks ────────────────────────────
def run_startup_checks() -> list[str]:
    warnings = []

    tess = get_tesseract_path()
    if tess is None:
        logger.warning(
            "Tesseract not found. "
            "Image OCR will not work.")
        warnings.append("tesseract_missing")
    else:
        logger.info(f"Tesseract found: {tess}")

    if not start_ollama_server():
        logger.warning(
            "Ollama not running and could not be started. "
            "Offline mode unavailable.")
        warnings.append("ollama_offline")
    else:
        logger.info("Ollama is running.")

    return warnings

# ── Main ──────────────────────────────────────
def main():
    logger.info("FileMind starting...")

    config = get_config()
    logger.info(
        f"Config loaded. "
        f"Mode: {config.get('mode')}")

    FileTracker()
    logger.info("Database initialized.")

    warnings = run_startup_checks()

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    app = MainWindow(startup_warnings=warnings)

    def handle_shutdown(sig, frame):
        logger.info("Shutdown signal received.")
        app.on_close()

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    logger.info("Launching GUI.")
    app.mainloop()
    logger.info("FileMind shut down cleanly.")

# Module-level references for testing
config = get_config()
tracker = FileTracker()

if __name__ == "__main__":
    main()
