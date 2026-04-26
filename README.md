<![CDATA[<div align="center">

# 🧠 FileMind

### AI-Powered Autonomous File Organization System

*Stop manually sorting your files. Let AI understand, categorize, and organize them for you.*

[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://python.org)
[![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20Windows-informational)](/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](/)

</div>

---

## 📖 What is FileMind?

FileMind is a desktop application that **automatically organizes your messy files** using AI. Point it at any folder — your Downloads, Documents, or project directory — and it will:

1. **Read** every file (PDFs, images, text files, spreadsheets, presentations)
2. **Understand** the content using OCR + AI models
3. **Categorize** each file into the right folder based on its actual content
4. **Rename** files with meaningful names
5. **Move** them into a clean, organized structure

It works **offline** (using [Ollama](https://ollama.ai)) or **online** (using Gemini, OpenAI, or Claude APIs via [LiteLLM](https://github.com/BerriAI/litellm)).

---

## ✨ Key Features

| Feature | Description |
|---------|-------------|
| 🤖 **Triple-Context AI** | Combines **filename + file content + parent directory name** for highly accurate categorization |
| 📂 **Folder-Aware Routing** | Scans your existing folder structure and routes files to matching directories instead of creating duplicates |
| 🔍 **Deep Content Extraction** | Reads PDFs, DOCX, PPTX, XLSX, CSV, images (via OCR), and plain text files |
| 🛡️ **Smart Safety Nets** | Never moves files to "Uncategorized" if they're already in a meaningful folder |
| 🔄 **Fuzzy Folder Matching** | If the AI garbles a folder name, the system auto-corrects to the closest existing folder |
| 📝 **Typed Uncategorized** | Truly unrecognizable files are sorted into `Uncategorized/PDFs/`, `Uncategorized/Images/`, etc. |
| ⏹️ **Auto-Stop** | Automatically shuts down after organizing all files — no idle resource usage |
| 🔐 **Secure API Keys** | Keys stored in OS keyring, encrypted fallback, or `.env` file |
| 📋 **File Logging** | Every move is logged to `filemind_logs.txt` inside the watched folder |
| 🧹 **Auto-Cleanup** | Empty folders are automatically deleted after files are moved out |
| ⚡ **Programming Asset Bypass** | Detects and SKIPs code files, notebooks, configs — never touches your projects |

---

## 🏗️ Architecture

```
filemind/
├── main.py                    # Application entry point & dependency checker
├── gui/
│   ├── main_window.py         # Main dashboard (CustomTkinter)
│   └── settings_window.py     # Settings panel (mode, categories, API keys)
├── service/
│   ├── watcher.py             # Filesystem observer (watchdog) + startup sweep
│   ├── ocr.py                 # Text extraction (PDFs, DOCX, images, etc.)
│   ├── categorizer.py         # AI prompt builder + response parser + fuzzy matching
│   └── file_ops.py            # Smart rename, move, dedup, logging
├── models/
│   ├── offline.py             # Ollama integration (phi3, moondream2)
│   └── online.py              # LiteLLM integration (Gemini, OpenAI, Claude)
├── db/
│   └── tracker.py             # DuckDB file tracker (hash-based dedup)
├── utils/
│   ├── config.py              # JSON config manager (~/.filemind/config.json)
│   └── platform.py            # Cross-platform paths & delays
├── requirements_linux.txt     # Python dependencies for Linux
├── requirements_windows.txt   # Python dependencies for Windows
├── .env.example               # API key template
└── integration_test.py        # Test suite with mocked dependencies
```

### How It Works

```mermaid
flowchart LR
    A[📄 File Detected] --> B[🔍 OCR / Extract Text]
    B --> C{🤖 AI Categorize}
    C -->|Category Found| D[✏️ Smart Rename]
    C -->|Uncategorized + In Folder| E[🛡️ Keep In Place]
    C -->|Truly Unknown| F[📁 Uncategorized/Type/]
    D --> G[📦 Move to Category Folder]
    G --> H[💾 Log + Track in DB]
```

---

## 🚀 Getting Started

### Prerequisites

| Requirement | Purpose |
|-------------|---------|
| **Python 3.10+** | Runtime |
| **Tesseract OCR** | Reading text from images and scanned PDFs |
| **Ollama** *(optional)* | Offline AI mode — runs locally, no API key needed |
| **API Key** *(optional)* | Online AI mode — Gemini, OpenAI, or Claude |

### Installation

#### 🐧 Linux

```bash
# 1. Clone the repo
git clone https://github.com/Ishan-oza/mind_your_files.git
cd mind_your_files

# 2. Install system dependency
sudo apt install tesseract-ocr

# 3. Install Python dependencies
pip install -r requirements_linux.txt

# 4. (Optional) Install Ollama for offline mode
curl -fsSL https://ollama.ai/install.sh | sh
ollama pull phi3:mini
ollama pull moondream2

# 5. Set up your API key (for online mode)
cp .env.example .env
# Edit .env and add your API key
```

#### 🪟 Windows

```bash
# 1. Clone the repo
git clone https://github.com/Ishan-oza/mind_your_files.git
cd mind_your_files

# 2. Install Tesseract
# Download from: https://github.com/UB-Mannheim/tesseract/wiki
# Install to: C:\Program Files\Tesseract-OCR\

# 3. Install Python dependencies
pip install -r requirements_windows.txt

# 4. (Optional) Install Ollama for offline mode
# Download from: https://ollama.ai/download/windows
# Then run:
ollama pull phi3:mini
ollama pull moondream2

# 5. Set up your API key (for online mode)
copy .env.example .env
# Edit .env and add your API key
```

### Running FileMind

```bash
python main.py
```

This opens the GUI where you can:
1. **Select a folder** to organize
2. **Choose mode** — Offline (Ollama) or Online (API)
3. **Click Start** — FileMind scans and organizes everything
4. It **auto-stops** when done

---

## ⚙️ Configuration

Settings are saved at `~/.filemind/config.json` and can be changed via the GUI or manually:

```json
{
  "watch_folder": "/home/user/Downloads",
  "mode": "offline",
  "recursive": false,
  "auto_start": false,
  "offline": {
    "text_model": "phi3:mini",
    "vision_model": "moondream2"
  },
  "categories": [
    "Finance", "Work", "Travel", "Medical", "Legal",
    "Personal", "Photos", "Videos", "Music", "Code",
    "Study", "Uncategorized"
  ]
}
```

### Default Categories

| Category | What goes here |
|----------|----------------|
| **Finance** | Invoices, receipts, bank statements, tax documents |
| **Work** | Meeting notes, reports, business correspondence |
| **Study** | Lecture notes, assignments, research papers, textbooks |
| **Medical** | Prescriptions, lab reports, health records |
| **Code** | Programming projects, scripts, technical docs |
| **Personal** | Personal letters, IDs, certificates |
| **Photos / Videos / Music** | Media files categorized by content |

> 💡 **Tip:** You can add custom categories like `"Research"`, `"Recipes"`, `"Hobbies"` via Settings.

---

## 🧠 AI Modes

### Offline Mode (Ollama)
- **No internet required** — everything runs locally
- Uses `phi3:mini` for text categorization
- Uses `moondream2` for image understanding
- **Free** — no API costs
- Slower but completely private

### Online Mode (LiteLLM)
- Supports **Gemini**, **OpenAI**, **Claude**, and 100+ other providers
- Default model: `gemini/gemini-2.5-flash`
- Much faster and more accurate than offline
- Requires an API key (set in `.env` or via GUI)

### API Key Setup

**Option 1:** Environment file
```bash
# .env
FILEMIND_API_KEY=your_api_key_here
```

**Option 2:** GUI Settings → Online Mode → Enter & Validate Key

**Option 3:** Stored automatically in your OS keyring (most secure)

---

## 🔧 How the AI Categorizes

FileMind doesn't just look at filenames. It uses a **triple-context mapping** system:

```
┌─────────────────────────────────────────────────────┐
│                   AI CATEGORIZER                     │
│                                                     │
│  Signal 1: FILENAME                                 │
│  "ML_assignment_2.pdf"  →  ML-related               │
│                                                     │
│  Signal 2: CONTENT (first 3000 chars)               │
│  "Principal Component Analysis on Iris dataset..."  │
│  →  Machine Learning                                │
│                                                     │
│  Signal 3: PARENT DIRECTORY                         │
│  Found inside "ML/" folder  →  Strong hint          │
│                                                     │
│  Signal 4: EXISTING FOLDERS                         │
│  "02-ML/", "Study/Electronics/" exist  →            │
│  Route to matching folder                           │
│                                                     │
│  RESULT: 02-ML  ✅                                   │
└─────────────────────────────────────────────────────┘
```

### Fuzzy Folder Matching

If the AI garbles a folder name (e.g., `"OEConsumer_Electronics_Module_"` instead of `"OE"`), FileMind automatically detects the shorter existing folder is a prefix and routes to the correct location.

### Safety Nets

- ✅ If the AI says "Uncategorized" but the file is already in a meaningful folder → **file stays put**
- ✅ Programming files (`.py`, `.ipynb`, `.js`, etc.) are automatically **SKIPPED**
- ✅ Files that were manually moved by the user are **never reorganized again**

---

## 📂 Supported File Types

| Type | Extensions | Extraction Method |
|------|-----------|-------------------|
| **PDF** | `.pdf` | pdfplumber (text) / Tesseract (scanned) |
| **Word** | `.docx`, `.doc` | python-docx |
| **PowerPoint** | `.pptx`, `.ppt` | python-pptx |
| **Spreadsheet** | `.xlsx`, `.xls`, `.csv` | pandas + openpyxl |
| **Text** | `.txt`, `.md`, `.log` | Direct read |
| **Images** | `.jpg`, `.png`, `.bmp`, `.tiff`, `.webp` | Tesseract OCR / Vision AI |

---

## 🗃️ Database & Tracking

FileMind uses **DuckDB** to track every file it processes:

- **SHA-256 hash** — prevents reprocessing the same file
- **Original path** — where the file was found
- **Final path** — where it was moved to
- **Category** — what the AI decided
- **User-modified flag** — if you manually moved a file, FileMind respects that

### Clearing the Database

```bash
# One-liner
python -c "from db.tracker import FileTracker; FileTracker().clear_all()"

# Or just delete the file (auto-recreated on next launch)
rm ~/.filemind/tracker.duckdb
```

---

## 🧪 Testing

```bash
# Run the full test suite
python integration_test.py

# Lint check
pip install ruff
ruff check .
```

---

## 📁 Project Structure Details

| Module | Responsibility |
|--------|---------------|
| `main.py` | Entry point — checks dependencies, initializes DB, launches GUI |
| `gui/main_window.py` | Dashboard with Start/Stop, folder selector, status display |
| `gui/settings_window.py` | Mode toggle, category editor, API key management |
| `service/watcher.py` | Filesystem monitoring via `watchdog` + initial sweep logic |
| `service/ocr.py` | Extracts text from 15+ file types using pdfplumber, python-docx, Tesseract |
| `service/categorizer.py` | Builds AI prompts, parses responses, fuzzy-matches folder names |
| `service/file_ops.py` | Handles rename, move, dedup, logging, empty folder cleanup |
| `models/offline.py` | Ollama HTTP client for local AI inference |
| `models/online.py` | LiteLLM wrapper for cloud AI (Gemini, OpenAI, Claude) |
| `db/tracker.py` | Thread-safe DuckDB tracker with hash-based deduplication |
| `utils/config.py` | Singleton JSON config with dot-notation access |
| `utils/platform.py` | Cross-platform app directory and process delay settings |

---

## 🤝 Contributing

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## 📄 License

This project is open source and available under the [MIT License](LICENSE).

---

<div align="center">

**Made with ❤️ by [Ishan Oza](https://github.com/Ishan-oza)**

*If FileMind saved you time, consider giving it a ⭐!*

</div>
]]>
