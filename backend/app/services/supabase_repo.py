"""
Supabase PostgreSQL + Storage repository layer for SmartDoc.
Routes all privileged database & private bucket operations exclusively through
the backend using SUPABASE_SECRET_KEY.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from .supabase_client import (
    BUCKET_GENERATED_ARCHIVES,
    BUCKET_GENERATED_DOCS,
    BUCKET_MASTER_TEMPLATES,
    delete_storage_objects,
    get_supabase,
)

HARVIK_INTERNSHIP_UUID = str(uuid.uuid5(uuid.NAMESPACE_DNS, "harvik-internship-master"))
HARVIK_WO_UUID = str(uuid.uuid5(uuid.NAMESPACE_DNS, "harvik-work-order-master"))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def resolve_template_uuid(template_id: str) -> str:
    if template_id in ("harvik-internship-master", "harvik_master"):
        return HARVIK_INTERNSHIP_UUID
    if template_id in ("harvik-work-order-master", "harvik_wo_master"):
        return HARVIK_WO_UUID
    return template_id


def compute_record_hash(document_type: str, data: dict[str, Any]) -> str:
    canonical = json.dumps({"type": document_type, "data": data}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def ensure_master_templates(
    *,
    internship_placeholders: list[str],
    internship_size: int,
    internship_pages: int,
    wo_size: int,
    wo_pages: int,
) -> None:
    sb = get_supabase()
    if sb is None:
        return

    existing_ids = {
        row["id"] for row in (sb.table("templates").select("id").execute().data or [])
    }

    if HARVIK_INTERNSHIP_UUID not in existing_ids:
        sb.table("templates").insert(
            {
                "id": HARVIK_INTERNSHIP_UUID,
                "name": "HARVIK Internship Offer Letter (Master)",
                "document_type": "internship",
                "kind": "docx",
                "file_path": "internship/harvik_internship_master.docx",
                "preview_pdf_path": "internship/NK_INTERNSHIP.pdf",
                "is_harvik_master": True,
                "placeholders": internship_placeholders,
                "page_count": internship_pages,
                "file_size": internship_size,
                "description": (
                    "Official HarvikTechnologies Private Limited 3-page internship offer letter "
                    "combining NK_INTERNSHIP.docx design assets with complete NK_INTERNSHIP.pdf content."
                ),
            }
        ).execute()

    if HARVIK_WO_UUID not in existing_ids:
        sb.table("templates").insert(
            {
                "id": HARVIK_WO_UUID,
                "name": "HARVIK Work Order (Master)",
                "document_type": "work_order",
                "kind": "pdf",
                "file_path": "work_order/Harvik_WO_02.pdf",
                "preview_pdf_path": "work_order/Harvik_WO_02.pdf",
                "is_harvik_master": True,
                "placeholders": [],
                "page_count": wo_pages,
                "file_size": wo_size,
                "description": "Official HarvikTechnologies Private Limited Work Order reference master PDF.",
            }
        ).execute()


# ---------------- TEMPLATES ---------------- #

def list_templates(document_type: Optional[str] = None) -> list[dict[str, Any]]:
    sb = get_supabase()
    q = sb.table("templates").select("*")
    if document_type:
        q = q.eq("document_type", document_type)
    rows = q.order("is_harvik_master", desc=True).order("created_at", desc=True).execute().data or []
    return rows


def get_template(template_id: str) -> Optional[dict[str, Any]]:
    sb = get_supabase()
    tid = resolve_template_uuid(template_id)
    try:
        uuid.UUID(tid)
    except ValueError:
        return None
    rows = sb.table("templates").select("*").eq("id", tid).limit(1).execute().data or []
    return rows[0] if rows else None


def insert_template(payload: dict[str, Any]) -> dict[str, Any]:
    sb = get_supabase()
    res = sb.table("templates").insert(payload).execute()
    return res.data[0]


def delete_template(template_id: str) -> None:
    sb = get_supabase()
    tid = resolve_template_uuid(template_id)
    row = get_template(tid)
    if not row:
        return
    if row.get("is_harvik_master"):
        raise ValueError("Master template cannot be deleted.")
    to_remove = [p for p in (row.get("file_path"), row.get("preview_pdf_path")) if p]
    if to_remove:
        delete_storage_objects(BUCKET_MASTER_TEMPLATES, to_remove)
    sb.table("templates").delete().eq("id", tid).execute()


# ---------------- JOBS, RECORDS & GENERATED DOCUMENTS ---------------- #

def create_job_with_records(
    *,
    document_type: str,
    template_id: Optional[str],
    template_name: str,
    mode: str,
    items: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """
    Create a generation_jobs row and document_records rows ONLY.
    generated_documents rows are inserted AFTER each PDF is successfully
    uploaded to private Supabase Storage.
    """
    sb = get_supabase()
    job_id = str(uuid.uuid4())
    tid = resolve_template_uuid(template_id) if template_id else None

    sb.table("generation_jobs").insert(
        {
            "id": job_id,
            "template_id": tid,
            "template_name": template_name,
            "document_type": document_type,
            "mode": mode,
            "total_documents": len(items),
            "successful_documents": 0,
            "failed_documents": 0,
            "status": "running",
        }
    ).execute()

    seen_hashes: set[str] = set()
    work_items: list[dict[str, Any]] = []

    for it in items:
        rhash = compute_record_hash(document_type, it["payload"])
        if rhash in seen_hashes and it.get("dedup_identical"):
            continue
        seen_hashes.add(rhash)

        rec_id = str(uuid.uuid4())
        doc_id = str(uuid.uuid4())
        sb.table("document_records").insert(
            {
                "id": rec_id,
                "job_id": job_id,
                "document_type": document_type,
                "record_hash": rhash,
                "record_data": it["payload"],
            }
        ).execute()

        work_items.append(
            {
                "id": doc_id,
                "job_id": job_id,
                "record_id": rec_id,
                "document_type": document_type,
                "display_name": it["display_name"],
                "reference_code": it.get("reference_code") or "",
                "file_name": it["file_name"],
                "metadata": it.get("metadata") or {},
                "_payload": it["payload"],
            }
        )

    if len(work_items) != len(items):
        sb.table("generation_jobs").update({"total_documents": len(work_items)}).eq("id", job_id).execute()

    return job_id, work_items


def insert_generated_doc(row: dict[str, Any]) -> dict[str, Any]:
    """Insert a generated_documents metadata row (called after Storage upload succeeds)."""
    sb = get_supabase()
    res = sb.table("generated_documents").insert(row).execute()
    return res.data[0]


def upsert_generated_doc(row: dict[str, Any]) -> dict[str, Any]:
    """Insert or update a generated_documents metadata row (used for retries and failures)."""
    sb = get_supabase()
    res = sb.table("generated_documents").upsert(row, on_conflict="id").execute()
    return res.data[0]


def create_job_bundle(
    *,
    document_type: str,
    template_id: Optional[str],
    template_name: str,
    mode: str,
    items: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Backwards-compatible alias calling create_job_with_records."""
    return create_job_with_records(
        document_type=document_type,
        template_id=template_id,
        template_name=template_name,
        mode=mode,
        items=items,
    )


def update_generated_doc(doc_id: str, updates: dict[str, Any]) -> None:
    sb = get_supabase()
    sb.table("generated_documents").update(updates).eq("id", doc_id).execute()


def refresh_job_status(
    job_id: str,
    *,
    zip_pdf_path: Optional[str] = None,
    zip_docx_path: Optional[str] = None,
    error_message: Optional[str] = None,
    finalize: bool = False,
) -> None:
    sb = get_supabase()
    job_rows = sb.table("generation_jobs").select("total_documents").eq("id", job_id).limit(1).execute().data or []
    planned_total = (job_rows[0].get("total_documents") or 0) if job_rows else 0

    docs = (
        sb.table("generated_documents")
        .select("status")
        .eq("job_id", job_id)
        .execute()
        .data
        or []
    )
    ok = sum(1 for d in docs if d["status"] == "completed")
    fail = sum(1 for d in docs if d["status"] == "failed")
    total = max(planned_total, len(docs))
    if not finalize:
        status = "running"
        completed_at = None
    else:
        fail = max(fail, max(0, total - ok))
        if fail == 0 and ok == total and total > 0:
            status = "completed"
        elif ok > 0 and fail > 0:
            status = "partial"
        else:
            status = "failed"
        completed_at = utc_now()

    upd: dict[str, Any] = {
        "total_documents": total,
        "successful_documents": ok,
        "failed_documents": fail,
        "status": status,
        "completed_at": completed_at,
    }
    if zip_pdf_path is not None:
        upd["zip_pdf_path"] = zip_pdf_path
    if zip_docx_path is not None:
        upd["zip_docx_path"] = zip_docx_path
    if error_message is not None:
        upd["error_message"] = error_message

    sb.table("generation_jobs").update(upd).eq("id", job_id).execute()


def list_jobs(document_type: str) -> list[dict[str, Any]]:
    sb = get_supabase()
    return (
        sb.table("generation_jobs")
        .select("*")
        .eq("document_type", document_type)
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )


def get_job_with_documents(job_id: str) -> tuple[Optional[dict[str, Any]], list[dict[str, Any]]]:
    sb = get_supabase()
    jobs = sb.table("generation_jobs").select("*").eq("id", job_id).limit(1).execute().data or []
    if not jobs:
        return None, []
    docs = (
        sb.table("generated_documents")
        .select("*, document_records(record_data)")
        .eq("job_id", job_id)
        .order("created_at", desc=False)
        .execute()
        .data
        or []
    )
    return jobs[0], docs


def reset_failed_docs(job_id: str) -> list[dict[str, Any]]:
    sb = get_supabase()
    failed = (
        sb.table("generated_documents")
        .select("*, document_records(record_data)")
        .eq("job_id", job_id)
        .eq("status", "failed")
        .execute()
        .data
        or []
    )
    if not failed:
        return []
    sb.table("generated_documents").update({"status": "pending", "error_message": None}).eq(
        "job_id", job_id
    ).eq("status", "failed").execute()
    sb.table("generation_jobs").update(
        {"status": "running", "completed_at": None, "error_message": None}
    ).eq("id", job_id).execute()
    return failed


def delete_job(job_id: str) -> bool:
    sb = get_supabase()
    job, docs = get_job_with_documents(job_id)
    if not job:
        return False

    doc_paths = []
    for d in docs:
        if d.get("file_path"):
            doc_paths.append(d["file_path"])
        if d.get("docx_path"):
            doc_paths.append(d["docx_path"])
    delete_storage_objects(BUCKET_GENERATED_DOCS, doc_paths)

    archive_paths = [p for p in (job.get("zip_pdf_path"), job.get("zip_docx_path")) if p]
    delete_storage_objects(BUCKET_GENERATED_ARCHIVES, archive_paths)

    sb.table("generation_jobs").delete().eq("id", job_id).execute()
    return True


def list_generated_documents(
    document_type: Optional[str] = None, search: str = "", job_id: str = ""
) -> list[dict[str, Any]]:
    sb = get_supabase()
    q = sb.table("generated_documents").select("*, document_records(record_data)")
    if document_type:
        q = q.eq("document_type", document_type)
    if job_id.strip():
        q = q.eq("job_id", job_id.strip())
    if search.strip():
        term = search.strip()
        q = q.or_(
            f"display_name.ilike.%{term}%,reference_code.ilike.%{term}%,file_name.ilike.%{term}%"
        )
    return q.order("created_at", desc=True).limit(500).execute().data or []


def get_generated_document(doc_id: str) -> Optional[dict[str, Any]]:
    sb = get_supabase()
    rows = (
        sb.table("generated_documents")
        .select("*, document_records(record_data)")
        .eq("id", doc_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    return rows[0] if rows else None


def delete_generated_document(doc_id: str) -> bool:
    sb = get_supabase()
    doc = get_generated_document(doc_id)
    if not doc:
        return False
    paths = [p for p in (doc.get("file_path"), doc.get("docx_path")) if p]
    delete_storage_objects(BUCKET_GENERATED_DOCS, paths)
    sb.table("generated_documents").delete().eq("id", doc_id).execute()
    if doc.get("record_id"):
        sb.table("document_records").delete().eq("id", doc["record_id"]).execute()
    return True


# ---------------- WORK ORDER TERMS PRESETS ---------------- #

def list_wo_presets() -> list[dict[str, Any]]:
    sb = get_supabase()
    return (
        sb.table("wo_terms_presets")
        .select("*")
        .order("is_default", desc=True)
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )


def create_wo_preset(name: str, terms_conditions: list[dict[str, Any]]) -> dict[str, Any]:
    sb = get_supabase()
    res = (
        sb.table("wo_terms_presets")
        .insert({"name": name.strip(), "terms_conditions": terms_conditions, "is_default": False})
        .execute()
    )
    return res.data[0]


def delete_wo_preset(preset_id: str) -> None:
    sb = get_supabase()
    rows = sb.table("wo_terms_presets").select("is_default").eq("id", preset_id).limit(1).execute().data or []
    if not rows:
        raise KeyError("Preset not found.")
    if rows[0].get("is_default"):
        raise ValueError("Default Harvik preset cannot be deleted.")
    sb.table("wo_terms_presets").delete().eq("id", preset_id).execute()


# ---------------- SETTINGS ---------------- #

def get_app_settings(defaults: dict[str, Any]) -> dict[str, Any]:
    sb = get_supabase()
    rows = sb.table("app_settings").select("*").execute().data or []
    result = dict(defaults)
    for r in rows:
        result[r["key"]] = r["value"]
    return result


def update_app_settings(updates: dict[str, Any], allowed_keys: set[str]) -> None:
    sb = get_supabase()
    for k, v in updates.items():
        if v is None or k not in allowed_keys:
            continue
        if k == "ai_api_key" and "••••" in str(v):
            continue
        sb.table("app_settings").upsert({"key": k, "value": v, "updated_at": utc_now()}).execute()
