"""
main.py
FileMind — Application Entry Point
Person C | Step 10

Wires all modules together and launches the app.
"""

# ── Step 1: Logging FIRST (before any other imports) ─────────────────────────
import logging
import os
from pathlib import Path

_log_dir = Path.home() / ".filemind"
_log_dir.mkdir(parents=True, exist_ok=True)
_log_file = _log_dir / "filemind.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(_log_file, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger(__name__)
logger.info("FileMind starting up...")

# ── Step 2: All other imports ─────────────────────────────────────────────────
import signal
import sys

from utils.config import Config
from utils.platform import get_tesseract_path
from db.tracker import FileTracker
from gui.main_window import MainWindow


# ── Step 3: Initialize Config ─────────────────────────────────────────────────
logger.info("Loading configuration...")
config = Config()
logger.info("Configuration loaded.")

# ── Step 4: Initialize FileTracker (creates DB if missing) ───────────────────
logger.info("Initializing database...")
tracker = FileTracker()
logger.info("Database ready.")

# ── Step 5: Check Tesseract availability ──────────────────────────────────────
tesseract_path = get_tesseract_path()
if tesseract_path is None:
    logger.warning(
        "Tesseract not found. OCR will not work for image-based files. "
        "Install Tesseract and ensure it is on your PATH."
    )
else:
    logger.info(f"Tesseract found at: {tesseract_path}")

# ── Step 6–9: Launch GUI and handle lifecycle ─────────────────────────────────

def main() -> None:
    # Step 6: Launch MainWindow
    logger.info("Launching MainWindow...")
    app = MainWindow()

    # Step 8: Clean shutdown handler
    def _shutdown(signum, frame):
        logger.info("FileMind shutting down...")
        try:
            app.on_close()
        except Exception as e:
            logger.error(f"Error during shutdown: {e}")
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    # Step 7: Auto-start watcher if configured
    watch_folder = config.get("watch_folder")
    auto_start   = config.get("auto_start")

    if auto_start and watch_folder:
        logger.info(
            f"Auto-start enabled. Starting service in 1s "
            f"(watch folder: {watch_folder})"
        )
        app.after(1000, app.start_service)
    else:
        logger.info("Auto-start not enabled or watch folder not set.")

    # Step 9: Enter GUI event loop
    logger.info("FileMind is running.")
    app.mainloop()
    logger.info("FileMind shutting down...")


if __name__ == "__main__":
    main()
