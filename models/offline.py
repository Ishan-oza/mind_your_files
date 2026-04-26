import httpx
import base64
import json
import logging
import pathlib
import subprocess

class OfflineModelError(Exception):
    pass

def check_ollama_running() -> bool:
    try:
        response = httpx.get("http://localhost:11434", timeout=3.0)
        return response.status_code == 200
    except Exception:
        return False

def start_ollama_server() -> bool:
    if check_ollama_running():
        return True
    try:
        logging.info("Starting Ollama server...")
        subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import time
        time.sleep(2)
        return check_ollama_running()
    except Exception as e:
        logging.error(f"Failed to start Ollama server: {e}")
        return False

def list_available_models() -> list[str]:
    try:
        response = httpx.get("http://localhost:11434/api/tags", timeout=5.0)
        response.raise_for_status()
        data = response.json()
        return [model["name"] for model in data.get("models", []) if "name" in model]
    except Exception as e:
        logging.warning(f"Error listing models: {e}")
        return []

def is_model_available(model_name: str) -> bool:
    models = list_available_models()
    for m in models:
        if model_name in m:
            return True
    return False

def pull_model(model_name: str, progress_callback=None) -> bool:
    try:
        url = "http://localhost:11434/api/pull"
        payload = {"name": model_name, "stream": True}
        with httpx.stream("POST", url, json=payload, timeout=None) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if line:
                    data = json.loads(line)
                    status = data.get("status")
                    if status:
                        logging.debug(f"Pull status: {status}")
                        if progress_callback is not None:
                            progress_callback(status)
                        if status == "success":
                            return True
        return False
    except Exception:
        return False

def generate_text(model: str, prompt: str) -> str:
    url = "http://localhost:11434/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False
    }
    try:
        response = httpx.post(url, json=payload, timeout=60.0)
        response.raise_for_status()
        return response.json().get("response", "").strip()
    except Exception as e:
        logging.error(f"Error generating text: {e}")
        return ""

def generate_with_image(model: str, prompt: str, image_path) -> str:
    try:
        path = pathlib.Path(image_path)
        with open(path, "rb") as f:
            b64_str = base64.b64encode(f.read()).decode("utf-8")
            
        url = "http://localhost:11434/api/generate"
        payload = {
            "model": model,
            "prompt": prompt,
            "images": [b64_str],
            "stream": False
        }
        
        response = httpx.post(url, json=payload, timeout=60.0)
        response.raise_for_status()
        return response.json().get("response", "").strip()
    except Exception as e:
        logging.error(f"Error generating with image: {e}")
        return ""

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    print("Ollama running:", check_ollama_running())
    print("Models:", list_available_models())

    if is_model_available("phi3:mini"):
        result = generate_text(
            "phi3:mini",
            "Reply with exactly one word: working")
        print("phi3:mini response:", result)
    else:
        print("phi3:mini not available. "
              "Run: ollama pull phi3:mini")
