from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Project directories (resolved strictly relative to this source file, never cwd)
APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent
FONTS_DIR = APP_DIR / "fonts"
IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


def _resolve_smartdoc_dir() -> Path:
    for candidate in (
        PROJECT_ROOT / "SmartDoc",
        BACKEND_DIR / "SmartDoc",
        APP_DIR / "SmartDoc",
    ):
        if candidate.is_dir() and (candidate / "templates").is_dir():
            return candidate
    return PROJECT_ROOT / "SmartDoc"


SMARTDOC_DIR = _resolve_smartdoc_dir()
ASSETS_DIR = SMARTDOC_DIR / "assets"
REFERENCE_TEMPLATES_DIR = SMARTDOC_DIR / "templates"

HARVIK_SOURCE_DOCX = REFERENCE_TEMPLATES_DIR / "NK_INTERNSHIP.docx"
HARVIK_REFERENCE_PDF = REFERENCE_TEMPLATES_DIR / "NK_INTERNSHIP.pdf"

# Independent Work Order paths & defaults
WO_BASE_DIR = SMARTDOC_DIR / "work_order"
WO_ASSETS_DIR = WO_BASE_DIR / "assets"
WO_TEMPLATES_DIR = WO_BASE_DIR / "templates"
WO_MASTER_PDF = WO_TEMPLATES_DIR / "Harvik_WO_02.pdf"

# On Vercel Linux serverless, /var/task is read-only; only /tmp is writable
_custom_storage = os.environ.get("SMARTDOC_STORAGE_DIR")
if _custom_storage:
    STORAGE_DIR = Path(_custom_storage)
elif IS_VERCEL and sys.platform != "win32":
    STORAGE_DIR = Path("/tmp/smartdoc_storage")
elif IS_VERCEL:
    STORAGE_DIR = Path(tempfile.gettempdir()) / "smartdoc_storage"
else:
    STORAGE_DIR = BACKEND_DIR / "storage"

TEMPLATES_STORAGE_DIR = STORAGE_DIR / "templates"
GENERATED_STORAGE_DIR = STORAGE_DIR / "generated"
WO_GENERATED_STORAGE_DIR = STORAGE_DIR / "work_orders"
TEMP_STORAGE_DIR = STORAGE_DIR / "tmp"
DB_PATH = STORAGE_DIR / "smartdoc.db"

for d in (STORAGE_DIR, TEMPLATES_STORAGE_DIR, GENERATED_STORAGE_DIR, WO_GENERATED_STORAGE_DIR, TEMP_STORAGE_DIR):
    d.mkdir(parents=True, exist_ok=True)

# Security & upload limits
MAX_TEMPLATE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_DATA_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB
ALLOWED_TEMPLATE_EXTENSIONS = {".docx", ".pdf"}
ALLOWED_DATA_EXTENSIONS = {".csv", ".xlsx", ".xls"}

DEFAULT_SETTINGS = {
    "converter_mode": "auto",  # auto | libreoffice | word_com
    "max_bulk_records": 500,
    "worker_concurrency": 2,
    "ai_provider": "none",  # none | openai | gemini
    "ai_model": "",
    "ai_api_key": "",
}

HARVIK_DEFAULT_VALUES = {
    "offer_date": "28 September 2026",
    "place": "Hyderabad",
    "offer_reference": "HT/INT/GAI/2026/101",
    "candidate_name": "NEMMADI NANDA KISHORE",
    "candidate_address": "Paravada, Visakhapatnam, Andhra Pradesh - 531021",
    "internship_role": "Generative AI and LLM Engineering Intern",
    "internship_start_date": "01 October 2026",
    "internship_end_date": "31 March 2027",
    "work_location": "Hybrid – remote-first; office presence as and when required",
    "working_hours": "10:00 AM to 5:00 PM, Monday to Friday.",
    "stipend": "₹5,000 per month, payable after successful completion of the one-month training period.",
}

HARVIK_PLACEHOLDER_LABELS = {
    "candidate_name": "Candidate Name",
    "candidate_address": "Candidate Address",
    "offer_reference": "Offer Reference",
    "offer_date": "Offer Date",
    "place": "Place",
    "internship_role": "Internship Role",
    "internship_start_date": "Start Date",
    "internship_end_date": "End Date",
    "work_location": "Work Location",
    "working_hours": "Working Hours",
    "stipend": "Stipend",
}

WO_DEFAULT_DATA = {
    "date": "03 November 2026",
    "place": "Hyderabad",
    "reference_number": "2026/GITAM/WO/02",
    "organization_name": "Gandhi Institute of Technology and Management (GITAM)",
    "recipient_address": "Hyderabad Campus,\nRudraram.",
    "attn_contacts": [
        {
            "name": "Dr. Kunada Dhana Sree Devi",
            "designation": "Associate Professor",
            "department": "Department of Artificial Intelligence and Data Science",
            "institution_campus": "GITAM Hyderabad Campus",
            "role": "PI",
        },
        {
            "name": "Dr. Kireet Muppavaram",
            "designation": "Assistant Professor",
            "department": "Department of Artificial Intelligence and Data Science",
            "institution_campus": "GITAM Hyderabad Campus",
            "role": "CO-PI",
        },
    ],
    "subject": "Issue of Work Order for the Design and Development of an AI-Driven Predictive Autoscaling and Intelligent Load Balancing Framework for Cloud Computing",
    "greeting": "Dear Sir",
    "intro_paragraph": "Further to the discussion we had on the subject, we hereby request you to start the development work for the agreed consultancy project titled “{{project_title}}”.",
    "project_title": "Design and Development of an AI-Driven Predictive Autoscaling and Intelligent Load Balancing Framework for Cloud Computing",
    "project_description": "",
    "items": [
        {
            "sno": "01",
            "description": "Design and Development of an AI-Driven Predictive Autoscaling and Intelligent Load Balancing Framework for Cloud Computing (including algorithms, prototype, testing, documentation & research manuscript)",
            "amount": "250000",
        }
    ],
    "terms_conditions": [
        {
            "kind": "numbered",
            "label": "Project Duration:",
            "text": "180 Days (extendable up to 365 days, if required).",
        },
        {
            "kind": "numbered",
            "label": "Payment Terms:",
            "text": "100% on completion of project.",
        },
    ],
}
