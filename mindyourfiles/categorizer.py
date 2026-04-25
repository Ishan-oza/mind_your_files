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
from utils.config import Config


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
    try:
        if ocr_result.get("content_type") == "unsupported":
            return "Uncategorized"

        if mode == "offline":
            return _categorize_offline(ocr_result, file_path)

        if mode == "online":
            return _categorize_online(ocr_result, file_path)

        # Unknown mode
        return "Uncategorized"

    except Exception:
        return "Uncategorized"


# ── Offline categorization (Ollama) ──────────────────────────────────────────

def _categorize_offline(ocr_result: dict, file_path: str | Path) -> str:
    """
    Categorize using local Ollama models.

    - Text files  → text_model directly
    - Image files → vision_model describes it, then text_model categorizes
    """
    config = Config()
    categories = config.get_categories()
    text_model = config.get("offline.text_model")
    vision_model = config.get("offline.vision_model")

    try:
        if not ocr_result.get("needs_vision"):
            # Has extractable text — go straight to text model
            prompt = build_text_prompt(ocr_result["text"], categories)
            response = generate_text(text_model, prompt)
            return clean_response(response, categories)

        else:
            # Image with no text — two-step: vision describe → text categorize
            desc_prompt = (
                "Describe what this image contains in 2-3 sentences. "
                "Focus on the subject matter and content type."
            )
            description = generate_with_image(vision_model, desc_prompt, file_path)

            prompt = build_text_prompt(description, categories)
            response = generate_text(text_model, prompt)
            return clean_response(response, categories)

    except OfflineModelError:
        return "Uncategorized"


# ── Online categorization (Claude API) ───────────────────────────────────────

def _categorize_online(ocr_result: dict, file_path: str | Path) -> str:
    """
    Categorize using the online Claude API.

    - Text files  → online_categorize_text
    - Image files → online_categorize_image
    """
    try:
        categories = Config().get_categories()

        if not ocr_result.get("needs_vision"):
            return online_categorize_text(ocr_result["text"], categories)
        else:
            return online_categorize_image(file_path, categories)

    except OnlineModelError:
        return "Uncategorized"


# ── Helper functions ─────────────────────────────────────────────────────────

def build_text_prompt(text: str, categories: list) -> str:
    """
    Build the classification prompt sent to the text model.

    Caps content at 3000 chars to stay within context limits.
    """
    return (
        f"You are a file organizer. Given the following file content, "
        f"choose exactly ONE category from this list: "
        f"{', '.join(categories)}.\n"
        f"Reply with only the category name, nothing else.\n\n"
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
    cleaned = response.strip()
    for category in categories:
        if category.lower() == cleaned.lower():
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
