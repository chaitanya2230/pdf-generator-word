"""
Backend-only Supabase client, private bucket management, signed URL generation,
and retry-safe Storage helpers. Credentials are loaded strictly from backend
environment variables (.env) and NEVER exposed to the frontend.
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from supabase import Client, create_client

from ..config import PROJECT_ROOT

logger = logging.getLogger("smartdoc.supabase")

# Load .env from project root or backend directory
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / "backend" / ".env")

BUCKET_MASTER_TEMPLATES = "master-templates"
BUCKET_COMPANY_ASSETS = "company-assets"
BUCKET_GENERATED_DOCS = "generated-documents"
BUCKET_GENERATED_ARCHIVES = "generated-archives"

ALL_PRIVATE_BUCKETS = [
    BUCKET_MASTER_TEMPLATES,
    BUCKET_COMPANY_ASSETS,
    BUCKET_GENERATED_DOCS,
    BUCKET_GENERATED_ARCHIVES,
]

_client: Optional[Client] = None
_tables_ready_cache: Optional[bool] = None


def get_supabase_url() -> str:
    return (os.environ.get("SUPABASE_URL") or "").strip()


def get_supabase_secret_key() -> str:
    return (os.environ.get("SUPABASE_SECRET_KEY") or "").strip()


def is_supabase_configured() -> bool:
    return bool(get_supabase_url() and get_supabase_secret_key())


def get_supabase() -> Optional[Client]:
    global _client
    if not is_supabase_configured():
        return None
    if _client is None:
        _client = create_client(get_supabase_url(), get_supabase_secret_key())
    return _client


def check_supabase_tables(force_recheck: bool = False) -> bool:
    """Return True if all required SmartDoc PostgreSQL tables exist and are accessible."""
    global _tables_ready_cache
    if _tables_ready_cache is not None and not force_recheck:
        return _tables_ready_cache
    sb = get_supabase()
    if sb is None:
        _tables_ready_cache = False
        return False
    try:
        for tbl in ("templates", "generation_jobs", "document_records", "generated_documents", "wo_terms_presets"):
            sb.table(tbl).select("id").limit(1).execute()
        _tables_ready_cache = True
        return True
    except Exception as exc:
        logger.warning("Supabase tables check incomplete: %s", exc)
        _tables_ready_cache = False
        return False


def ensure_private_buckets() -> dict[str, bool]:
    """Ensure all four private Supabase Storage buckets exist."""
    sb = get_supabase()
    if sb is None:
        return {}
    existing = {b.name: not bool(b.public) for b in sb.storage.list_buckets()}
    result: dict[str, bool] = {}
    for bname in ALL_PRIVATE_BUCKETS:
        if bname not in existing:
            sb.storage.create_bucket(bname, options={"public": False})
            result[bname] = True
        else:
            result[bname] = existing[bname]
    return result


def upload_bytes_with_retry(
    bucket: str,
    storage_path: str,
    data: bytes,
    content_type: str = "application/octet-stream",
    *,
    upsert: bool = True,
    max_attempts: int = 3,
) -> str:
    """Upload bytes to a private Supabase Storage bucket with exponential retry."""
    sb = get_supabase()
    if sb is None:
        raise RuntimeError("Supabase is not configured.")
    clean_path = storage_path.lstrip("/")
    last_err: Optional[Exception] = None
    for attempt in range(1, max_attempts + 1):
        try:
            sb.storage.from_(bucket).upload(
                path=clean_path,
                file=data,
                file_options={
                    "content-type": content_type,
                    "upsert": "true" if upsert else "false",
                },
            )
            return clean_path
        except Exception as exc:
            last_err = exc
            # If object already exists and upsert was false, treat as idempotent success
            if not upsert and ("already exists" in str(exc).lower() or "Duplicate" in str(exc)):
                return clean_path
            if attempt < max_attempts:
                time.sleep(0.5 * attempt)
    raise RuntimeError(f"Supabase upload failed for {bucket}/{clean_path}: {last_err}") from last_err


def upload_file_with_retry(
    bucket: str,
    storage_path: str,
    local_path: str | Path,
    content_type: str = "application/octet-stream",
    *,
    upsert: bool = True,
) -> str:
    raw = Path(local_path).read_bytes()
    return upload_bytes_with_retry(
        bucket, storage_path, raw, content_type=content_type, upsert=upsert
    )


def download_bytes(bucket: str, storage_path: str) -> bytes:
    sb = get_supabase()
    if sb is None:
        raise RuntimeError("Supabase is not configured.")
    clean_path = storage_path.lstrip("/")
    return sb.storage.from_(bucket).download(clean_path)


def create_signed_download_url(
    bucket: str,
    storage_path: str,
    expires_in: int = 3600,
    download_filename: Optional[str] = None,
) -> str:
    sb = get_supabase()
    if sb is None:
        raise RuntimeError("Supabase is not configured.")
    clean_path = storage_path.lstrip("/")
    opts: dict[str, Any] = {}
    if download_filename:
        opts["download"] = download_filename
    res = sb.storage.from_(bucket).create_signed_url(clean_path, expires_in, opts or None)
    signed = res.get("signedURL") or res.get("signedUrl") or ""
    if not signed:
        raise RuntimeError(f"Failed to generate signed URL for {bucket}/{clean_path}")
    return signed


def delete_storage_objects(bucket: str, paths: list[str]) -> None:
    sb = get_supabase()
    if sb is None or not paths:
        return
    clean_paths = [p.lstrip("/") for p in paths if p]
    if not clean_paths:
        return
    try:
        sb.storage.from_(bucket).remove(clean_paths)
    except Exception as exc:
        logger.warning("Failed removing objects from %s (%s): %s", bucket, clean_paths, exc)


def _list_folder_names(sb: Client, bucket: str, folder: str) -> set[str]:
    """Return existing object names in a bucket subfolder so startup skips redundant uploads."""
    try:
        items = sb.storage.from_(bucket).list(folder, {"limit": 100}) or []
        return {str(it.get("name")) for it in items if isinstance(it, dict) and it.get("name")}
    except Exception:
        return set()


def sync_master_assets_to_storage(
    *,
    internship_assets_dir: Path,
    internship_source_docx: Path,
    internship_reference_pdf: Path,
    internship_master_docx: Path,
    wo_assets_dir: Path,
    wo_master_pdf: Path,
) -> dict[str, Any]:
    """
    Upload permanent master templates & company brand assets into Supabase private
    buckets without overwriting existing master records unless missing.
    """
    sb = get_supabase()
    if sb is None:
        return {"configured": False}
    ensure_private_buckets()
    uploaded: list[str] = []

    existing_int_assets = _list_folder_names(sb, BUCKET_COMPANY_ASSETS, "internship")
    existing_wo_assets = _list_folder_names(sb, BUCKET_COMPANY_ASSETS, "work_order")
    existing_int_tmpls = _list_folder_names(sb, BUCKET_MASTER_TEMPLATES, "internship")
    existing_wo_tmpls = _list_folder_names(sb, BUCKET_MASTER_TEMPLATES, "work_order")

    # 1. Company assets (Internship + Work Order)
    for fname in ("top_logo.png", "watermark.png", "signature.png", "stamp.png"):
        p = internship_assets_dir / fname
        if p.is_file() and fname not in existing_int_assets:
            upload_file_with_retry(
                BUCKET_COMPANY_ASSETS, f"internship/{fname}", p, "image/png", upsert=False
            )
            uploaded.append(f"{BUCKET_COMPANY_ASSETS}/internship/{fname}")

    for fname in ("wo_top_logo.png", "wo_watermark.png", "wo_signature.png", "wo_stamp.png"):
        p = wo_assets_dir / fname
        if p.is_file() and fname not in existing_wo_assets:
            upload_file_with_retry(
                BUCKET_COMPANY_ASSETS, f"work_order/{fname}", p, "image/png", upsert=False
            )
            uploaded.append(f"{BUCKET_COMPANY_ASSETS}/work_order/{fname}")

    # 2. Master templates
    docx_mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if internship_source_docx.is_file() and "NK_INTERNSHIP.docx" not in existing_int_tmpls:
        upload_file_with_retry(
            BUCKET_MASTER_TEMPLATES, "internship/NK_INTERNSHIP.docx", internship_source_docx, docx_mime, upsert=False
        )
        uploaded.append(f"{BUCKET_MASTER_TEMPLATES}/internship/NK_INTERNSHIP.docx")
    if internship_master_docx.is_file() and "harvik_internship_master.docx" not in existing_int_tmpls:
        upload_file_with_retry(
            BUCKET_MASTER_TEMPLATES, "internship/harvik_internship_master.docx", internship_master_docx, docx_mime, upsert=False
        )
        uploaded.append(f"{BUCKET_MASTER_TEMPLATES}/internship/harvik_internship_master.docx")
    if internship_reference_pdf.is_file() and "NK_INTERNSHIP.pdf" not in existing_int_tmpls:
        upload_file_with_retry(
            BUCKET_MASTER_TEMPLATES, "internship/NK_INTERNSHIP.pdf", internship_reference_pdf, "application/pdf", upsert=False
        )
        uploaded.append(f"{BUCKET_MASTER_TEMPLATES}/internship/NK_INTERNSHIP.pdf")
    if wo_master_pdf.is_file() and "Harvik_WO_02.pdf" not in existing_wo_tmpls:
        upload_file_with_retry(
            BUCKET_MASTER_TEMPLATES, "work_order/Harvik_WO_02.pdf", wo_master_pdf, "application/pdf", upsert=False
        )
        uploaded.append(f"{BUCKET_MASTER_TEMPLATES}/work_order/Harvik_WO_02.pdf")

    return {"configured": True, "synced_count": len(uploaded)}
