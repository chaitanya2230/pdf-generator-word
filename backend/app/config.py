from __future__ import annotations

import os
from pathlib import Path

# Project directories
BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

SMARTDOC_DIR = PROJECT_ROOT / "SmartDoc"
ASSETS_DIR = SMARTDOC_DIR / "assets"
REFERENCE_TEMPLATES_DIR = SMARTDOC_DIR / "templates"

HARVIK_SOURCE_DOCX = REFERENCE_TEMPLATES_DIR / "NK_INTERNSHIP.docx"
HARVIK_REFERENCE_PDF = REFERENCE_TEMPLATES_DIR / "NK_INTERNSHIP.pdf"

STORAGE_DIR = BACKEND_DIR / "storage"
TEMPLATES_STORAGE_DIR = STORAGE_DIR / "templates"
GENERATED_STORAGE_DIR = STORAGE_DIR / "generated"
TEMP_STORAGE_DIR = STORAGE_DIR / "tmp"
DB_PATH = STORAGE_DIR / "smartdoc.db"

for d in (STORAGE_DIR, TEMPLATES_STORAGE_DIR, GENERATED_STORAGE_DIR, TEMP_STORAGE_DIR):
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
