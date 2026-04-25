import re
import shutil
import time
import logging
from pathlib import Path
from datetime import datetime

from db.tracker import FileTracker
from utils.platform import get_process_delay
from utils.config import get_config
from service.ocr import extract
from service.categorizer import categorize
from models.offline import generate_text
from models.online import categorize_text as online_text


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

    prompt = (
        "Given this file content, generate a short "
        "clean filename (2-5 words, no special "
        "characters, use underscores between words, "
        "no extension). The filename should describe "
        "what the file IS, not its category.\n"
        "Examples:\n"
        "  q3_sales_report\n"
        "  visa_application_form\n"
        "  paris_vacation_photo\n"
        "  python_interview_notes\n"
        "Reply with ONLY the filename, nothing else.\n\n"
        f"Category: {category}\n"
        f"Content: {text[:1000]}"
    )

    response = ""

    if mode == "offline":
        model = get_config().get("offline.text_model")
        response = generate_text(model, prompt)

    elif mode == "online":
        try:
            import anthropic
            from models.online import get_api_key
            key = get_api_key()
            if key:
                client = anthropic.Anthropic(api_key=key)
                msg = client.messages.create(
                    model="claude-3-5-haiku-20241022",
                    max_tokens=50,
                    messages=[{"role": "user", "content": prompt}],
                )
                response = msg.content[0].text
        except Exception:
            response = ""

    # Clean the response into a safe filename stem.
    cleaned = response.strip().lower()
    cleaned = cleaned.replace(" ", "_").replace("-", "_")
    # Strip any extension the model may have appended.
    cleaned = re.sub(r"\.[a-z0-9]{1,5}$", "", cleaned)
    # Remove quotes and anything that isn't alphanumeric or underscore.
    cleaned = re.sub(r"[^\w]", "", cleaned)

    if not cleaned:
        return original_path.stem.lower().replace(" ", "_")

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

    category_folder = watch_folder / category
    category_folder.mkdir(parents=True, exist_ok=True)
    destination = category_folder / final_name

    # Resolve name collision by appending a short hash.
    if destination.exists():
        short_hash = hex(hash(str(file_path)))[:4].lstrip("-")
        final_name = smart_name + "_" + short_hash + suffix
        destination = category_folder / final_name

    success = safe_move(file_path, destination)
    if success:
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

    if tracker.is_already_processed(file_hash):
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

    category = categorize(ocr_result, file_path, mode)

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
