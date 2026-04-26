"""
service/categorizer.py
FileMind — File Categorizer Service
Person C | Step 6

Combines OCR output with AI models (offline or online)
to decide a category for each file.
"""

from pathlib import Path

# ── Imports from Person B & config ───────────────────────────────────────────
from models.offline import (
    generate_text,
    generate_with_image,
    check_ollama_running,
    OfflineModelError,
)
from models.online import (
    categorize_text as online_categorize_text,
    categorize_image as online_categorize_image,
    OnlineModelError,
)
from utils.config import get_config


# ── Main entry point ─────────────────────────────────────────────────────────

def categorize(ocr_result: dict, file_path: str | Path, mode: str) -> str:
    """
    Categorize a file based on its OCR result and chosen AI mode.

    Args:
        ocr_result:  dict from service/ocr.py with keys:
                       content_type: "text" | "image" | "unsupported"
                       text:         extracted text (may be empty)
                       needs_vision: True if image with no extractable text
                       error:        None or error string
        file_path:   path to the original file (needed for vision models)
        mode:        "offline" (Ollama) or "online" (Claude API)

    Returns:
        A category string from config's categories list,
        or "Uncategorized" on any error / unsupported file.
    """
    file_path = Path(file_path)
    dir_name = file_path.parent.name
    try:
        if ocr_result.get("content_type") == "unsupported":
            return "Uncategorized"

        if mode == "offline":
            return _categorize_offline(ocr_result, file_path, dir_name)

        if mode == "online":
            return _categorize_online(ocr_result, file_path, dir_name)

        # Unknown mode
        return "Uncategorized"

    except Exception:
        return "Uncategorized"


# ── Offline categorization (Ollama) ──────────────────────────────────────────

def _categorize_offline(ocr_result: dict, file_path: str | Path, dir_name: str) -> str:
    """
    Categorize using local Ollama models.

    - Text files  → text_model directly
    - Image files → vision_model describes it, then text_model categorizes
    """
    config = get_config()
    categories = config.get_categories()
    text_model = config.get("offline.text_model")
    vision_model = config.get("offline.vision_model")

    try:
        if not ocr_result.get("needs_vision"):
            # Has extractable text — go straight to text model
            prompt = build_text_prompt(ocr_result["text"], categories, Path(file_path).name, dir_name)
            response = generate_text(text_model, prompt)
            return clean_response(response, categories)

        else:
            # Image with no text — two-step: vision describe → text categorize
            desc_prompt = (
                f"Describe what this image (originally named '{Path(file_path).name}') contains in 2-3 sentences. "
                "Focus on the subject matter and content type."
            )
            description = generate_with_image(vision_model, desc_prompt, file_path)

            prompt = build_text_prompt(description, categories, Path(file_path).name, dir_name)
            response = generate_text(text_model, prompt)
            return clean_response(response, categories)

    except OfflineModelError:
        return "Uncategorized"


# ── Online categorization (Claude API) ───────────────────────────────────────

def _categorize_online(ocr_result: dict, file_path: str | Path, dir_name: str) -> str:
    """
    Categorize using the online Claude API.

    - Text files  → online_categorize_text
    - Image files → online_categorize_image
    """
    try:
        categories = get_config().get_categories()

        if not ocr_result.get("needs_vision"):
            return online_categorize_text(ocr_result["text"], categories, Path(file_path).name, dir_name=dir_name)
        else:
            return online_categorize_image(file_path, categories, Path(file_path).name, dir_name=dir_name)

    except OnlineModelError:
        return "Uncategorized"


# ── Helper functions ─────────────────────────────────────────────────────────

def build_text_prompt(text: str, categories: list, filename: str, dir_name: str = "") -> str:
    """
    Build the classification prompt sent to the text model.

    Caps content at 3000 chars to stay within context limits.
    """
    dir_context = ""
    if dir_name:
        dir_context = (
            f"IMPORTANT CONTEXT: This file was found inside a directory named '{dir_name}'. "
            f"Use this directory name as a strong hint for the correct category. "
            f"If the directory name matches or relates to a category, prefer that category.\n\n"
        )

    return (
        f"You are a file organizer. We have a file originally named '{filename}'.\n"
        f"{dir_context}"
        f"Given the following file content, its original name, and its directory context, "
        f"choose exactly ONE category from this list: "
        f"{', '.join(categories)}.\n\n"
        f"STRICT RULES:\n"
        f"1. You may optionally append a relevant subcategory using a forward slash (e.g., Study/Physics).\n"
        f"2. Subcategories MUST be exactly 1 or 2 words. NEVER use full sentences.\n"
        f"3. If the file is an academic document, explicitly use standardized subcategories: Research_Paper, Question_Bank, Literature_Review, or Report.\n"
        f"4. If the file is a programming asset, code script, log file, or accuracy metric, output exactly: SKIP\n\n"
        f"Reply with only the exact path (or SKIP), nothing else.\n\n"
        f"Content: {text[:3000]}"
    )


def clean_response(response: str, categories: list) -> str:
    """
    Sanitize the model's raw response to a valid category.

    - Strips whitespace
    - Case-insensitive match against known categories
    - Returns correctly-cased category name if matched
    - Returns "Uncategorized" if no match found
    """
    # Take only the FIRST line — models often ramble after the answer.
    cleaned = response.strip().split("\n")[0].strip().replace("\\", "/")
    
    if cleaned.upper() == "SKIP":
        return "SKIP"
        
    parts = cleaned.split("/", 1)
    root = parts[0].strip()
    sub = parts[1].strip() if len(parts) > 1 else ""

    for category in categories:
        if category.lower() == root.lower():
            if sub:
                sub = "".join(c for c in sub if c.isalnum() or c in (" ", "-", "_"))
                sub = sub[:30].strip()
                if sub:
                    return f"{category}/{sub}"
            return category
            
    return "Uncategorized"


# ── Test block ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Requires Ollama running with phi3:mini
    fake_ocr_result = {
        "content_type": "text",
        "text": (
            "Invoice #4521\n"
            "Date: 2024-11-01\n"
            "Bill To: Acme Corp\n"
            "Item: Software License — $499.00\n"
            "Total Due: $499.00\n"
            "Please remit payment within 30 days."
        ),
        "needs_vision": False,
        "error": None,
    }

    print("FileMind — Categorizer Test")
    print("─" * 35)

    if not check_ollama_running():
        print("✗ Ollama is not running. Start it with: ollama serve")
    else:
        result = categorize(fake_ocr_result, "dummy_path.pdf", mode="offline")
        print(f"Category → {result}")
