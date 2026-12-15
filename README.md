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
│   │       ├── work_order_runner.py
│   │       ├── supabase_client.py   # Private Supabase Storage & client singleton
│   │       └── supabase_repo.py     # PostgreSQL CRUD for jobs, records & docs
│   ├── supabase_schema.sql          # PostgreSQL tables, service_role grants & RLS
│   ├── tests/
│   │   └── test_supabase_persistence.py
│   └── requirements.txt
├── frontend/                        # React + TypeScript + Tailwind CSS + Lucide Icons
│   └── src/
├── .env.example                     # Backend environment variable template
└── start.ps1                        # Windows one-step launcher
```

## Supabase Cloud Persistence & Storage Architecture

SmartDoc automatically persists generated PDFs, DOCX files, templates, and bulk ZIP archives in **Supabase PostgreSQL** and **4 private Supabase Storage buckets** (configured via backend-only credentials; `SUPABASE_SECRET_KEY` is never exposed to the browser):

| Component | Name / Path | Purpose |
|---|---|---|
| **Private Bucket** | `master-templates` | Master Internship DOCX/PDF & Work Order PDF + custom uploaded templates |
| **Private Bucket** | `company-assets` | Permanent HARVIK logos, watermarks, signatures, and stamps |
| **Private Bucket** | `generated-documents` | Generated PDFs/DOCX separated into `internship/` and `work-orders/` folders with unique filenames |
| **Private Bucket** | `generated-archives` | Bulk PDF and DOCX ZIP exports (without overwriting individual cloud PDFs) |
| **PostgreSQL Tables** | `templates`, `generation_jobs`, `document_records`, `generated_documents`, `wo_terms_presets`, `app_settings` | UUID keys, foreign-key integrity, and strict RLS blocking anonymous access |

### Reliability & Security Guarantees
- **Upload-first persistence**: Files upload cleanly to `generated-documents` before inserting metadata into `generated_documents` (`id`, `job_id`, `record_id`, `document_type`, `file_name`, `file_path`, `created_at`).
- **Rollback safety**: If upload or PostgreSQL insert fails, orphaned Storage files are rolled back, temporary local folders are deleted, and an HTTP `500` error is returned rather than silently succeeding.
- **Private Signed URLs**: All cloud downloads use time-limited signed URLs (`GET /api/documents/{doc_id}/download/{kind}?signed=true`, `GET /api/document-history/{doc_id}/signed-url`).
- **Document History API**:
  - `GET /api/document-history` (`?document_type=internship|work_order&search=&job_id=`)
  - `GET /api/document-history/{doc_id}/signed-url`
  - `DELETE /api/document-history/{doc_id}`

## Installation & Execution

### 1. Configure Environment & Supabase Database
Copy `.env.example` to `.env` in the repository root and set your Supabase credentials:
```env
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_SECRET_KEY=sb_secret_your_secret_key_here
```
Run `backend/supabase_schema.sql` once in the **Supabase SQL Editor** to create the PostgreSQL tables, indexes, and RLS policies. *(If `.env` is not configured, SmartDoc falls back cleanly to local SQLite + filesystem storage for development.)*

### 2. Backend Setup
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
*Note: DOCX-to-PDF conversion automatically uses LibreOffice headless (`soffice`) if installed, or Microsoft Word COM automation on Windows.*

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run build
```
For frontend hot-reload development:
```bash
npm run dev
```

### 4. Windows One-Step Launcher
```powershell
.\start.ps1
```
Open `http://127.0.0.1:8000` in your browser (no authentication required; opens directly on the Dashboard).

### 5. Run Persistence Integration Tests
```bash
cd backend
python tests/test_supabase_persistence.py
```
Verifies single Internship generation, single Work Order generation, bulk generation (unique filenames + individual uploads), ZIP export preservation, private signed URL downloads, `/api/document-history` queries, and simulated failure rollback.

## Deploying on Vercel / Render / Railway

- **Frontend / Serverless All-in-One (Vercel)**: Pre-configured via [`vercel.json`](vercel.json), [`api/index.py`](api/index.py), and root [`requirements.txt`](requirements.txt). Import `https://github.com/chaitanya2230/pdf-generator-word` with **Framework Preset: Other** and add `SUPABASE_URL` and `SUPABASE_SECRET_KEY` in Environment Variables so all generated PDFs persist permanently in Supabase Storage & PostgreSQL instead of ephemeral `/tmp` storage.
- **Dedicated Python Backend (Render / Railway)**: Run `uvicorn app.main:app --host 0.0.0.0 --port $PORT` inside `backend/` with `SUPABASE_URL` and `SUPABASE_SECRET_KEY` configured (and LibreOffice installed for DOCX fidelity).
