import re
import shutil
import time
import logging
from pathlib import Path

from db.tracker import FileTracker
from utils.platform import get_process_delay
from utils.config import get_config
from service.ocr import extract
from service.categorizer import categorize
from models.offline import generate_text


# ------------------------------------------------------------------ #
# Uncategorized file-type routing                                      #
# ------------------------------------------------------------------ #

_UNCATEGORIZED_TYPE_MAP = {
    ".jpg": "Images", ".jpeg": "Images", ".png": "Images",
    ".bmp": "Images", ".tiff": "Images", ".webp": "Images", ".gif": "Images",
    ".pdf": "PDFs",
    ".docx": "Documents", ".doc": "Documents",
    ".pptx": "Presentations", ".ppt": "Presentations",
    ".xlsx": "Spreadsheets", ".xls": "Spreadsheets", ".csv": "Spreadsheets",
    ".txt": "Text", ".md": "Text", ".log": "Text",
    ".mp3": "Audio", ".wav": "Audio", ".flac": "Audio",
    ".mp4": "Video", ".avi": "Video", ".mkv": "Video",
}


# ------------------------------------------------------------------ #
# File movement                                                        #
# ------------------------------------------------------------------ #

def safe_move(src: Path, dst: Path, retries: int = 5) -> bool:
    """Move *src* to *dst*, retrying on PermissionError.

    Returns True on success, False after all retries are exhausted.
    """
    for attempt in range(1, retries + 1):
        try:
            shutil.move(str(src), str(dst))
            return True
        except PermissionError:
            logging.warning(
                f"Retry {attempt}/{retries} moving {src.name}"
            )
            time.sleep(get_process_delay())
        except Exception as e:
            logging.error(f"safe_move unexpected error: {e}")
            return False

    logging.error(f"safe_move failed after {retries} retries: {src}")
    return False


# ------------------------------------------------------------------ #
# Smart filename generation                                            #
# ------------------------------------------------------------------ #

def generate_smart_filename(
    ocr_result: dict,
    original_path: Path,
    category: str,
    mode: str,
) -> str:
    """Ask the active AI model for a short descriptive filename stem.

    Returns a clean snake_case string with NO file extension.
    Falls back to the original stem on any failure.
    """
    text = ocr_result.get("text", "").strip()
    if not text:
        return original_path.stem.lower()

    dir_name = original_path.parent.name
    prompt = (
        f"You are a file naming assistant. We have a file originally named '{original_path.name}' "
        f"that belongs in the category '{category}'."
    )
    if dir_name:
        prompt += f" It was found inside a directory named '{dir_name}'."
    prompt += (
        "\nRead the content below and use it along with the original filename and directory context "
        "to generate a short, simple, logical file name (e.g. 'module_1_tv_and_radio').\n"
        "Do not use massive chunks of text. Keep it extremely concise (max 5 words).\n"
        "Use snake_case, no special characters, no extension.\n"
        f"Content: {text[:1000]}"
    )

    response = ""

    if mode == "offline":
        model = get_config().get("offline.text_model")
        response = generate_text(model, prompt)

    elif mode == "online":
        try:
            import litellm
            from models.online import get_api_key, DEFAULT_MODEL
            key = get_api_key()
            if key:
                msg = litellm.completion(
                    model=DEFAULT_MODEL,
                    api_key=key,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=50,
                )
                response = msg.choices[0].message.content or ""
        except Exception:
            response = ""

    # Clean the response into a safe filename stem.
    # Take only the FIRST line — models often explain after the answer.
    cleaned = response.strip().split("\n")[0].strip().lower()
    cleaned = cleaned.replace(" ", "_").replace("-", "_")
    # Strip any extension the model may have appended.
    cleaned = re.sub(r"\.[a-z0-9]{1,5}$", "", cleaned)
    # Remove quotes and anything that isn't alphanumeric or underscore.
    cleaned = re.sub(r"[^\w]", "", cleaned)
    # HARD CAP: Linux max filename component is 255, but keep it sane.
    cleaned = cleaned[:50]

    if not cleaned:
        return original_path.stem.lower().replace(" ", "_")[:50]

    return cleaned


# ------------------------------------------------------------------ #
# Category folder placement                                            #
# ------------------------------------------------------------------ #

def move_to_category(
    file_path: Path,
    category: str,
    watch_folder: Path,
    ocr_result: dict,
    mode: str,
) -> "Path | None":
    """Generate a smart name, create the category folder, and move the file.

    Returns the final destination Path on success, None on failure.
    """
    smart_name = generate_smart_filename(
        ocr_result, file_path, category, mode
    )
    suffix = file_path.suffix
    final_name = smart_name + suffix

    # Route bare "Uncategorized" files into type-specific subfolders.
    # If the AI already assigned a subcategory (e.g. "Uncategorized/SomeSub"), keep it.
    if category == "Uncategorized":
        ext_lower = file_path.suffix.lower()
        type_folder = _UNCATEGORIZED_TYPE_MAP.get(ext_lower, "Other")
        category = f"Uncategorized/{type_folder}"

    category_folder = watch_folder / category
    category_folder.mkdir(parents=True, exist_ok=True)
    destination = category_folder / final_name

    # Resolve name collision by appending a short hash.
    if destination.exists():
        short_hash = format(abs(hash(str(file_path))), 'x')[:4]
        final_name = smart_name + "_" + short_hash + suffix
        destination = category_folder / final_name

    success = safe_move(file_path, destination)
    if success:
        log_file = watch_folder / "filemind_logs.txt"
        try:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Moved: {file_path.name} -> {category}/{final_name}\n")
        except Exception as e:
            logging.error(f"Failed to write log: {e}")
            
        parent = file_path.parent
        if parent != watch_folder and parent.is_dir():
            try:
                parent.rmdir()
                logging.info(f"Deleted empty folder: {parent.name}")
            except OSError:
                pass
                
        return destination
    return None


# ------------------------------------------------------------------ #
# Core processing pipeline                                             #
# ------------------------------------------------------------------ #

def process_file(
    file_path: Path,
    mode: str,
    watch_folder: Path,
    service_moves: set,
) -> bool:
    """Run the full FileMind pipeline for a single file.

    1. Hash → dedup check
    2. OCR/extract
    3. Categorize
    4. Smart rename + move
    5. Record in tracker

    Returns True on successful processing, False otherwise.
    """
    tracker = FileTracker()

    file_hash = tracker.compute_hash(file_path)
    if file_hash == "":
        logging.error(f"Could not hash: {file_path}")
        return False

    if tracker.is_already_processed(file_hash, file_path):
        logging.info(f"Already processed: {file_path.name}")
        return False

    if tracker.is_user_modified(file_path):
        logging.info(f"User-managed, skipping: {file_path.name}")
        return False

    ocr_result = extract(file_path)

    if ocr_result["content_type"] == "unsupported":
        logging.info(f"Unsupported type: {file_path.name}")
        return False

    if ocr_result.get("error"):
        logging.error(
            f"OCR error on {file_path.name}: {ocr_result['error']}"
        )
        return False

    category = categorize(ocr_result, file_path, mode, watch_folder=watch_folder)

    if category.upper() == "SKIP":
        logging.info(f"⏭️ Skipping programming/system asset: {file_path.name}")
        tracker.add_file(file_hash, str(file_path), str(file_path), "SKIP")
        return True

    # SAFETY NET: If AI returns "Uncategorized" but the file is already
    # inside a meaningful subfolder, don't move it — leave it where it is.
    if category == "Uncategorized" and file_path.parent != watch_folder:
        parent_name = file_path.parent.name
        # Don't protect the Uncategorized folder itself
        if parent_name != "Uncategorized" and not parent_name.startswith("."):
            logging.info(
                f"🛡️ Keeping {file_path.name} in '{parent_name}/' — "
                f"AI returned Uncategorized but file is already in a meaningful folder"
            )
            tracker.add_file(file_hash, str(file_path), str(file_path), f"KEPT/{parent_name}")
            return True

    service_moves.add(str(file_path))

    final_path = move_to_category(
        file_path, category, watch_folder, ocr_result, mode
    )

    service_moves.discard(str(file_path))

    if final_path is None:
        logging.error(f"Move failed: {file_path.name}")
        return False

    tracker.add_file(
        file_hash,
        str(file_path),
        str(final_path),
        category,
    )

    logging.info(f"✅ {file_path.name} → {category}/{final_path.name}")
    return True
