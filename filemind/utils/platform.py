import os
import platform
import subprocess
from pathlib import Path

_system = platform.system()


def get_app_dir() -> Path:
    """Return the FileMind app directory, creating it if needed."""
    if _system == "Windows":
        base = os.environ.get("APPDATA")
        app_dir = Path(base) / ".filemind"
    else:
        app_dir = Path.home() / ".filemind"

    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def get_tesseract_path() -> str | None:
    """Return the path to the Tesseract executable, or None if not found."""
    if _system == "Windows":
        candidate = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
        return str(candidate) if candidate.exists() else None

    # Linux / macOS
    linux_candidates = [
        Path("/usr/bin/tesseract"),
        Path("/usr/local/bin/tesseract"),
    ]
    for candidate in linux_candidates:
        if candidate.exists():
            return str(candidate)

    # Fall back to `which tesseract`
    try:
        result = subprocess.run(
            ["which", "tesseract"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        path = result.stdout.strip()
        if path and Path(path).exists():
            return path
    except (subprocess.SubprocessError, FileNotFoundError):
        pass

    return None


def get_process_delay() -> float:
    """Return the recommended file-processing delay in seconds."""
    if _system == "Windows":
        return 2.5
    return 1.5


def get_ollama_install_instructions() -> str:
    """Return OS-appropriate Ollama installation instructions."""
    if _system == "Windows":
        return "Download Ollama from https://ollama.com/download"
    return "Run: curl -fsSL https://ollama.com/install.sh | sh"


def get_default_browse_dir() -> Path:
    """Return the default directory for the file-browse dialog."""
    if _system == "Windows":
        return Path.home() / "Documents"
    return Path.home()
