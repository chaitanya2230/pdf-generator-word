# SmartDoc – AI-Powered Bulk Document & PDF Generator

Full-stack web application for generating personalized DOCX & PDF documents in bulk while preserving exact company template branding, watermarks, headers, footers, stamps, and signatures.

## Project Structure

```text
├── NK INTERNSHIP.docx          # Original master design template
├── NK INTERNSHIP.pdf           # Original 3-page content reference
├── SmartDoc/
│   ├── assets/                 # Permanent company brand assets
│   │   ├── top_logo.png
│   │   ├── watermark.png
│   │   ├── signature.png
│   │   └── stamp.png
│   └── templates/
│       ├── NK_INTERNSHIP.docx
│       └── NK_INTERNSHIP.pdf
├── backend/                    # FastAPI + Python document automation engine
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── models.py
│   │   └── services/
│   │       ├── template_builder.py
│   │       ├── docx_engine.py
│   │       ├── pdf_template_engine.py
│   │       ├── pdf_converter.py
│   │       ├── data_importer.py
│   │       ├── ai_service.py
│   │       └── job_runner.py
│   └── requirements.txt
├── frontend/                   # React + TypeScript + Tailwind CSS + Lucide Icons
│   └── src/
└── start.ps1                   # Quick-start PowerShell launcher
```

## Quick Start

### 1. Backend
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend
```bash
cd frontend
npm install
npm run build
```
Or run Vite dev server during development:
```bash
npm run dev
```

### 3. Windows One-Step Launcher
```powershell
.\start.ps1
```
Then open `http://127.0.0.1:8000` in your browser.
