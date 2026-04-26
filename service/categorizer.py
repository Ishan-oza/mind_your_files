"""
service/categorizer.py
FileMind — File Categorizer Service
Person C | Step 6

Combines OCR output with AI models (offline or online)
to decide a category for each file.
"""

import logging
import os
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

def categorize(ocr_result: dict, file_path: str | Path, mode: str, watch_folder: str | Path = "") -> str:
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
        watch_folder: the root watch folder to scan existing subfolders

    Returns:
        A category string from config's categories list,
        or "Uncategorized" on any error / unsupported file.
    """
    file_path = Path(file_path)
    dir_name = file_path.parent.name

    # Scan existing subfolders for context-aware categorization
    existing_folders = []
    if watch_folder:
        existing_folders = _scan_existing_folders(Path(watch_folder))

    try:
        if ocr_result.get("content_type") == "unsupported":
            return "Uncategorized"

        if mode == "offline":
            return _categorize_offline(ocr_result, file_path, dir_name, existing_folders)

        if mode == "online":
            return _categorize_online(ocr_result, file_path, dir_name, existing_folders)

        # Unknown mode
        return "Uncategorized"

    except Exception as e:
        logging.error(f"Categorization failed for {file_path.name}: {e}")
        return "Uncategorized"


# ── Offline categorization (Ollama) ──────────────────────────────────────────

def _categorize_offline(ocr_result: dict, file_path: str | Path, dir_name: str, existing_folders: list[str] = None) -> str:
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
            prompt = build_text_prompt(ocr_result["text"], categories, Path(file_path).name, dir_name, existing_folders)
            response = generate_text(text_model, prompt)
            return clean_response(response, categories, existing_folders)

        else:
            # Image with no text — two-step: vision describe → text categorize
            desc_prompt = (
                f"Describe what this image (originally named '{Path(file_path).name}') contains in 2-3 sentences. "
                "Focus on the subject matter and content type."
            )
            description = generate_with_image(vision_model, desc_prompt, file_path)

            prompt = build_text_prompt(description, categories, Path(file_path).name, dir_name, existing_folders)
            response = generate_text(text_model, prompt)
            return clean_response(response, categories, existing_folders)

    except OfflineModelError:
        return "Uncategorized"


# ── Online categorization (Claude API) ───────────────────────────────────────

def _categorize_online(ocr_result: dict, file_path: str | Path, dir_name: str, existing_folders: list[str] = None) -> str:
    """
    Categorize using the online Claude API.

    - Text files  → online_categorize_text
    - Image files → online_categorize_image
    """
    try:
        categories = get_config().get_categories()

        if not ocr_result.get("needs_vision"):
            return online_categorize_text(
                ocr_result["text"], categories, Path(file_path).name,
                dir_name=dir_name, existing_folders=existing_folders,
            )
        else:
            return online_categorize_image(
                file_path, categories, Path(file_path).name,
                dir_name=dir_name, existing_folders=existing_folders,
            )

    except OnlineModelError:
        return "Uncategorized"


# ── Helper functions ─────────────────────────────────────────────────────────

# ── Folder scanner ───────────────────────────────────────────────────────────

def _scan_existing_folders(watch_folder: Path) -> list[str]:
    """Scan the watch folder for existing subdirectories.

    Returns a sorted list of relative paths like:
      ['02-ML', '02-ML/01-Numpy', 'Study', 'Study/Electronics', ...]
    Skips Uncategorized and hidden directories.
    """
    result = []
    try:
        for root, dirs, _files in os.walk(watch_folder):
            # Skip hidden dirs and Uncategorized
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "Uncategorized"]
            rel = os.path.relpath(root, watch_folder)
            if rel != ".":
                result.append(rel)
    except Exception:
        pass
    return sorted(result)


def build_text_prompt(text: str, categories: list, filename: str, dir_name: str = "", existing_folders: list[str] = None) -> str:
    """
    Build the classification prompt sent to the text model.

    Caps content at 3000 chars to stay within context limits.
    """
    dir_context = ""
    if dir_name:
        dir_context = (
            f"IMPORTANT CONTEXT: This file was found inside a directory named '{dir_name}'. "
            f"Use this directory name as a STRONG hint for the correct category. "
            f"If the directory name matches or relates to a category, you MUST prefer that category.\n\n"
        )

    folder_hint = ""
    if existing_folders:
        folder_hint = (
            f"EXISTING FOLDERS in the file system that you can route files to:\n"
            f"{', '.join(existing_folders)}\n"
            f"If the file clearly belongs in one of these existing folders, output that folder path exactly.\n\n"
        )

    return (
        f"You are a file organizer. We have a file originally named '{filename}'.\n"
        f"{dir_context}"
        f"{folder_hint}"
        f"Choose exactly ONE target from this list of top-level categories: "
        f"{', '.join(categories)}.\n\n"
        f"STRICT RULES:\n"
        f"1. You may use any of the EXISTING FOLDERS listed above as the target. Output the folder path exactly.\n"
        f"2. Otherwise, pick a top-level category and optionally append a subcategory with a forward slash (e.g., Study/Physics).\n"
        f"3. Subcategories MUST be exactly 1 or 2 words. NEVER use full sentences.\n"
        f"4. If the file is an academic document, use standardized subcategories: Research_Paper, Question_Bank, Literature_Review, or Report.\n"
        f"5. If the file is a programming asset, code script, log file, or accuracy metric, output exactly: SKIP\n"
        f"6. NEVER output 'Uncategorized' if the content clearly belongs to a category or existing folder. Only use Uncategorized as the absolute last resort.\n\n"
        f"Reply with only the exact path (or SKIP), nothing else.\n\n"
        f"Content: {text[:3000]}"
    )


def clean_response(response: str, categories: list, existing_folders: list[str] = None) -> str:
    """
    Sanitize the model's raw response to a valid category.

    - Strips whitespace
    - Matches against existing folders first (exact match, then fuzzy)
    - Falls back to case-insensitive match against known categories
    - Returns "Uncategorized" if no match found
    """
    # Take only the FIRST line — models often ramble after the answer.
    cleaned = response.strip().split("\n")[0].strip().replace("\\", "/")
    
    if cleaned.upper() == "SKIP":
        return "SKIP"

    if existing_folders:
        # Split into root/sub for analysis
        parts = cleaned.split("/", 1)
        root = parts[0].strip()
        sub = parts[1].strip() if len(parts) > 1 else ""

        # ① If we have root/sub, try to match sub against existing children
        if sub:
            for folder in existing_folders:
                folder_parts = folder.split("/")
                if folder_parts[0].lower() == root.lower():
                    # Get all direct children of this root
                    children = [
                        f for f in existing_folders
                        if f.startswith(folder_parts[0] + "/") and f.count("/") == 1
                    ]
                    # Sort by name length ASCENDING — shortest (cleanest) first
                    children.sort(key=lambda x: len(x.split("/")[-1]))

                    sub_lower = sub.lower()

                    # Exact sub match
                    exact_match = None
                    for f2 in children:
                        f2_name = f2.split("/")[-1].lower()
                        if f2_name == sub_lower:
                            exact_match = f2
                            break

                    # Check if a SHORTER sibling is a prefix of the match.
                    # If so, the shorter folder is real and the longer one is
                    # AI-generated garbage (e.g. "OE" vs "OEConsumer_Electronics")
                    # BUT: "ML" should NOT steal "ML_lab" — if the next char
                    # after the prefix is a separator (_, -), it's a real name.
                    for child in children:
                        child_name = child.split("/")[-1].lower()
                        cn_len = len(child_name)
                        if (sub_lower.startswith(child_name)
                                and cn_len < len(sub_lower)):
                            next_char = sub_lower[cn_len]
                            # If next char is a separator, this is a real subfolder name
                            if next_char in ("_", "-", " ", "/"):
                                continue
                            logging.info(f"Fuzzy matched '{sub}' → existing folder '{child}'")
                            return child

                    # No shorter prefix found — exact match is genuine
                    if exact_match:
                        return exact_match

                    # Create a clean subcategory (capped at 30 chars)
                    sub_clean = "".join(c for c in sub if c.isalnum() or c in (" ", "-", "_"))
                    sub_clean = sub_clean[:30].strip()
                    if sub_clean:
                        return f"{folder_parts[0]}/{sub_clean}"
                    return folder_parts[0]

        # ② Exact match for root-only (no sub)
        for folder in existing_folders:
            if cleaned.lower() == folder.lower():
                return folder

        # ③ Root-only match: just the top-level folder
        for folder in existing_folders:
            folder_parts = folder.split("/")
            if folder_parts[0].lower() == root.lower() and "/" not in folder:
                return folder

        # ④ FUZZY FALLBACK: AI output doesn't split cleanly.
        # Check if any existing folder is contained in the response.
        # Sort by depth (deepest first) so "Study/Electronics" beats "Study"
        sorted_folders = sorted(existing_folders, key=lambda f: f.count("/"), reverse=True)
        cleaned_lower = cleaned.lower()
        for folder in sorted_folders:
            if folder.lower() in cleaned_lower:
                logging.info(f"Fuzzy substring matched '{cleaned}' → existing folder '{folder}'")
                return folder

    # Standard category matching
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
