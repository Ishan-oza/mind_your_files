import base64
import hashlib
import logging
import os
import platform
import json
from pathlib import Path

import keyring
from keyring.errors import NoKeyringError
from cryptography.fernet import Fernet
import litellm

# Load .env file if present (for FILEMIND_API_KEY)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Litellm format allows dynamically supporting Gemini, Anthropic, OpenAI, etc.
# Defaulting to Gemini based on provided key, but can be overridden.
DEFAULT_MODEL = "gemini/gemini-2.5-flash"
KEYRING_SERVICE = "filemind"
KEYRING_USERNAME = "llm_api_key"

class OnlineModelError(Exception):
    pass

def _get_fernet_key() -> bytes:
    seed = platform.node()
    hashed = hashlib.sha256(seed.encode()).digest()
    return base64.urlsafe_b64encode(hashed)

def _fallback_path() -> Path:
    return Path.home() / ".filemind" / ".keystore"

def _fallback_write(value: str):
    f = Fernet(_get_fernet_key())
    encrypted = f.encrypt(value.encode())
    path = _fallback_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encrypted)

def _fallback_read() -> str | None:
    path = _fallback_path()
    if not path.exists():
        return None
    f = Fernet(_get_fernet_key())
    try:
        return f.decrypt(path.read_bytes()).decode()
    except Exception:
        return None

def _fallback_delete():
    path = _fallback_path()
    if path.exists():
        path.unlink()

def set_api_key(key: str) -> bool:
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, key)
        return True
    except NoKeyringError:
        _fallback_write(key)
        return True
    except Exception:
        logging.error("Failed to set API key in keyring.")
        return False

def get_api_key() -> str | None:
    """Retrieve API key. Priority: keyring → encrypted fallback → .env file."""
    try:
        key = keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
        if key:
            return key
    except NoKeyringError:
        key = _fallback_read()
        if key:
            return key
    except Exception:
        pass
    # Final fallback: environment variable (from .env or shell)
    return os.environ.get("FILEMIND_API_KEY")

def clear_api_key() -> bool:
    try:
        keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except NoKeyringError:
        _fallback_delete()
    except Exception:
        pass
    return True

def validate_api_key(key: str, model: str = DEFAULT_MODEL) -> bool:
    try:
        # litellm requires the key passed directly to avoid env var dependency
        litellm.completion(
            model=model,
            api_key=key,
            messages=[{"role": "user", "content": "Reply with one word: valid"}],
            max_tokens=10
        )
        return True
    except litellm.AuthenticationError:
        logging.error("API key validation failed")
        return False
    except Exception:
        logging.error("API key validation failed")
        return False

def categorize_text(text: str, categories: list[str], filename: str, model: str = DEFAULT_MODEL, dir_name: str = "", existing_folders: list[str] = None) -> str:
    key = get_api_key()
    if not key:
        raise OnlineModelError("No API key set")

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
            f"If the file clearly belongs in one of these existing folders, use that folder path as the category.\n\n"
        )

    prompt = (
        f"You are a file organizer. We have a file originally named '{filename}'.\n"
        f"{dir_context}"
        f"{folder_hint}"
        f"Choose exactly ONE target from this list of top-level categories: "
        f"{', '.join(categories)}.\n\n"
        f"STRICT RULES:\n"
        f"1. You may use any of the EXISTING FOLDERS listed above as the target.\n"
        f"2. Otherwise pick a top-level category, optionally with a subcategory (e.g., Study/Physics).\n"
        f"3. Subcategories MUST be exactly 1 or 2 words.\n"
        f"4. If the file is a programming asset, code script, log file, or accuracy metric, output exactly: SKIP\n"
        f"5. NEVER output 'Uncategorized' unless no category fits at all.\n\n"
        'Reply with ONLY a valid JSON object in this format:\n'
        '{"category": "Insert Category/Subcategory Here"}\n'
        '(Or if rule 4 applies: {"category": "SKIP"})\n\n'
        f"Content: {text[:3000]}"
    )
    
    try:
        response = litellm.completion(
            model=model,
            api_key=key,
            messages=[{"role": "user", "content": prompt}]
        )
        result = (response.choices[0].message.content or "").strip()
        
        # Try to parse JSON first
        try:
            clean_result = result.replace("```json", "").replace("```", "").strip()
            data = json.loads(clean_result)
            parsed_cat = data.get("category", "")
            
            if parsed_cat.upper() == "SKIP":
                return "SKIP"
            
            parts = parsed_cat.replace("\\", "/").split("/", 1)
            root = parts[0].strip()
            sub = parts[1].strip() if len(parts) > 1 else ""
            
            for cat in categories:
                if cat.lower() == root.lower():
                    if sub:
                        sub = "".join(c for c in sub if c.isalnum() or c in (" ", "-", "_"))
                        sub = sub[:30].strip()
                        if sub:
                            return f"{cat}/{sub}"
                    return cat
        except Exception:
            pass
            
        # Fallback to fuzzy substring match
        for cat in categories:
            if cat.lower() in result.lower():
                return cat
        return "Uncategorized"
    except Exception as e:
        raise OnlineModelError(f"Failed to categorize text: {e}")

def categorize_image(image_path, categories: list[str], filename: str, model: str = DEFAULT_MODEL, dir_name: str = "", existing_folders: list[str] = None) -> str:
    key = get_api_key()
    if not key:
        raise OnlineModelError("No API key set")
        
    path = Path(image_path)
    try:
        with open(path, "rb") as f:
            base64_string = base64.b64encode(f.read()).decode("utf-8")
    except Exception as e:
        raise OnlineModelError(f"Failed to read image: {e}")
        
    ext = path.suffix.lower()
    media_type = "image/jpeg"
    if ext == ".png":
        media_type = "image/png"
    elif ext == ".gif":
        media_type = "image/gif"
    elif ext == ".webp":
        media_type = "image/webp"
        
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
            f"If the file clearly belongs in one of these existing folders, use that folder path as the category.\n\n"
        )

    prompt = (
        f"You are a file organizer. We have an image file originally named '{filename}'.\n"
        f"{dir_context}"
        f"{folder_hint}"
        f"Choose exactly ONE target from this list of top-level categories: "
        f"{', '.join(categories)}.\n\n"
        f"STRICT RULES:\n"
        f"1. You may use any of the EXISTING FOLDERS listed above as the target.\n"
        f"2. Otherwise pick a top-level category, optionally with a subcategory (e.g., Study/Physics).\n"
        f"3. Subcategories MUST be exactly 1 or 2 words.\n"
        f"4. If the file is a programming asset, code script, log file, or accuracy metric, output exactly: SKIP\n"
        f"5. NEVER output 'Uncategorized' unless no category fits at all.\n\n"
        'Reply with ONLY a valid JSON object in this format:\n'
        '{"category": "Insert Category/Subcategory Here"}\n'
        '(Or if rule 4 applies: {"category": "SKIP"})'
    )
    
    # litellm standard image format (OpenAI compatible API format)
    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": prompt},
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:{media_type};base64,{base64_string}"
                }
            }
        ]
    }]
    
    try:
        response = litellm.completion(
            model=model,
            api_key=key,
            messages=messages
        )
        result = (response.choices[0].message.content or "").strip()
        
        # Try to parse JSON first
        try:
            clean_result = result.replace("```json", "").replace("```", "").strip()
            data = json.loads(clean_result)
            parsed_cat = data.get("category", "")
            
            if parsed_cat.upper() == "SKIP":
                return "SKIP"
            
            parts = parsed_cat.replace("\\", "/").split("/", 1)
            root = parts[0].strip()
            sub = parts[1].strip() if len(parts) > 1 else ""
            
            for cat in categories:
                if cat.lower() == root.lower():
                    if sub:
                        sub = "".join(c for c in sub if c.isalnum() or c in (" ", "-", "_"))
                        sub = sub[:30].strip()
                        if sub:
                            return f"{cat}/{sub}"
                    return cat
        except Exception:
            pass
            
        # Fallback to fuzzy substring match
        for cat in categories:
            if cat.lower() in result.lower():
                return cat
        return "Uncategorized"
    except Exception as e:
        raise OnlineModelError(f"Failed to categorize image: {e}")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    key = input("Enter API key to test (or press Enter to skip): ").strip()
    if key:
        valid = validate_api_key(key)
        print("Key valid:", valid)
        if valid:
            set_api_key(key)
            result = categorize_text(
                "This is an invoice for $500 from ABC Corp dated March 2024",
                ["Finance", "Work", "Travel", "Medical", "Uncategorized"],
                "invoice_abc_corp.pdf",
            )
            print("Category:", result)
    else:
        print("Skipped.")
