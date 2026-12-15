# SmartDoc – AI-Powered Bulk Document & PDF Generator

Full-stack web application featuring two independent, high-fidelity document generators for **HarvikTechnologies Private Limited**:

1. **Internship Offer Letter Generator** — Combines `NK INTERNSHIP.docx` (design master) and `NK INTERNSHIP.pdf` (3-page content reference) with dynamic placeholders, live preview, manual multi-candidate input, Excel/CSV bulk generation, and ZIP export.
2. **Work Order Generator** — Preserves `Harvik_WO_02.pdf` letterhead, `WORK ORDER` banner, watermark, footer, signature, and stamp while supporting dynamic recipients/Attn contacts, multi-row INR deliverables table, Indian numbering & amount-in-words (`Thousand`, `Lakh`, `Crore`), editable/reorderable Terms & Conditions with reusable presets, and grouped Excel/CSV bulk generation.

## Project Structure

```text
├── NK INTERNSHIP.docx              # Master Internship design template
├── NK INTERNSHIP.pdf               # Complete 3-page Internship content reference
├── Harvik_WO_02.pdf                # Master Work Order reference template
├── SmartDoc/
│   ├── assets/                     # Permanent Internship brand assets
│   │   ├── top_logo.png
│   │   ├── watermark.png
│   │   ├── signature.png
│   │   └── stamp.png
│   ├── templates/
│   │   ├── NK_INTERNSHIP.docx
│   │   └── NK_INTERNSHIP.pdf
│   └── work_order/                 # Independent Work Order assets & master PDF
│       ├── assets/
│       │   ├── wo_top_logo.png
│       │   ├── wo_watermark.png
│       │   ├── wo_signature.png
│       │   └── wo_stamp.png
│       └── templates/
│           └── Harvik_WO_02.pdf
├── backend/                        # FastAPI + Python document engine
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── models.py
│   │   ├── routers/
│   │   │   └── work_orders.py
│   │   └── services/
│   │       ├── template_builder.py
│   │       ├── docx_engine.py
│   │       ├── pdf_template_engine.py
│   │       ├── pdf_converter.py
│   │       ├── data_importer.py
│   │       ├── ai_service.py
│   │       ├── job_runner.py
│   │       ├── work_order_engine.py
│   │       ├── work_order_importer.py
│   │       └── work_order_runner.py
│   └── requirements.txt
├── frontend/                       # React + TypeScript + Tailwind CSS + Lucide Icons
│   └── src/
└── start.ps1                       # Windows one-step launcher
```

## Installation & Execution

### 1. Backend Setup
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
*Note: DOCX-to-PDF conversion automatically uses LibreOffice headless (`soffice`) if installed, or Microsoft Word COM automation on Windows.*

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run build
```
For frontend hot-reload development:
```bash
npm run dev
```

### 3. Windows One-Step Launcher
```powershell
.\start.ps1
```
Open `http://127.0.0.1:8000` in your browser (no authentication required; opens directly on the Dashboard).

## Deploying on Vercel

This repository is pre-configured for **Vercel** via [`vercel.json`](vercel.json), [`api/index.py`](api/index.py), and lean root [`requirements.txt`](requirements.txt):

1. Import the GitHub repository (`https://github.com/chaitanya2230/pdf-generator-word`) in the Vercel Dashboard.
2. Leave **Framework Preset** as **Other** (Vercel automatically reads `vercel.json` to build `frontend/dist` and deploy `/api/*` via Python serverless functions).
3. Click **Deploy**.
   - On Vercel, storage automatically uses `/tmp/smartdoc_storage` (ephemeral per serverless instance) and DOCX-to-PDF conversion uses the built-in pure-Python PyMuPDF renderer with bundled Unicode fonts (`backend/app/fonts/DejaVuSans*.ttf`).
   - For persistent multi-user cloud storage in production, configure an external database/object storage (e.g., Supabase Storage).
