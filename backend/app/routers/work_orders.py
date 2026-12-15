"""
Independent API router for the HarvikTechnologies Work Order PDF Generator.
Mounted at /api/work-orders without affecting any Internship Offer Letter endpoints.
Routes through Supabase PostgreSQL & private Storage buckets when configured & initialized.
"""
from __future__ import annotations

import json
import shutil
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from ..config import (
    ALLOWED_DATA_EXTENSIONS,
    MAX_DATA_FILE_SIZE_BYTES,
    TEMP_STORAGE_DIR,
    WO_ASSETS_DIR,
    WO_DEFAULT_DATA,
    WO_GENERATED_STORAGE_DIR,
    WO_MASTER_PDF,
)
from ..database import get_all_settings, get_conn, utc_now
from ..services import supabase_repo
from ..services.pdf_converter import (
    probe_runtime_readiness,
    render_pdf_bytes_base64,
    render_pdf_pages_base64,
    validate_pdf,
)
from ..services.supabase_client import (
    BUCKET_GENERATED_ARCHIVES,
    BUCKET_GENERATED_DOCS,
    check_supabase_tables,
    create_signed_download_url,
    download_bytes,
)
from ..services.work_order_engine import (
    DEFAULT_TERMS,
    MissingWorkOrderAssetError,
    REQUIRED_WO_ASSETS,
    format_indian_inr,
    indian_amount_in_words,
    render_work_order_pdf,
    validate_work_order_assets,
)
from ..services.work_order_importer import parse_work_order_spreadsheet
from ..services.work_order_runner import enqueue_work_order_job, retry_failed_work_order_job

router = APIRouter(prefix="/api/work-orders", tags=["work-orders"])


class AttnContactIn(BaseModel):
    name: str = ""
    designation: str = ""
    department: str = ""
    institution_campus: str = ""
    role: str = ""


class WorkOrderItemIn(BaseModel):
    sno: str = "01"
    description: str = ""
    amount: Any = "0"


class TermConditionIn(BaseModel):
    kind: str = "numbered"  # numbered | paragraph
    label: str = ""
    text: str = ""


class WorkOrderPayload(BaseModel):
    date: str = ""
    place: str = ""
    reference_number: str = ""
    organization_name: str = ""
    recipient_address: str = ""
    attn_contacts: list[AttnContactIn] = Field(default_factory=list)
    subject: str = ""
    greeting: str = "Dear Sir"
    intro_paragraph: str = ""
    project_title: str = ""
    project_description: str = ""
    items: list[WorkOrderItemIn] = Field(min_length=1)
    terms_conditions: Optional[list[TermConditionIn]] = None


class TermsPresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    terms_conditions: list[TermConditionIn] = Field(min_length=1)


class WorkOrderGenerateReq(BaseModel):
    records: list[WorkOrderPayload] = Field(min_length=1)
    mode: str = "single"


def _row_to_wo_job(r) -> dict[str, Any]:
    return {
        "id": r["id"],
        "mode": r["mode"],
        "status": r["status"],
        "total_count": r["total_count"],
        "success_count": r["success_count"],
        "failed_count": r["failed_count"],
        "has_zip_pdf": bool(r["zip_pdf_path"] and Path(r["zip_pdf_path"]).is_file()),
        "error_message": r["error_message"],
        "created_at": r["created_at"],
        "completed_at": r["completed_at"],
    }


def _sb_to_wo_job(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r["id"],
        "mode": r.get("mode") or "single",
        "status": r["status"],
        "total_count": r.get("total_documents") or 0,
        "success_count": r.get("successful_documents") or 0,
        "failed_count": r.get("failed_documents") or 0,
        "has_zip_pdf": bool(r.get("zip_pdf_path")),
        "error_message": r.get("error_message"),
        "created_at": r["created_at"],
        "completed_at": r.get("completed_at"),
    }


def _row_to_wo_doc(r) -> dict[str, Any]:
    return {
        "id": r["id"],
        "job_id": r["job_id"],
        "reference_number": r["reference_number"],
        "organization_name": r["organization_name"],
        "filename_base": r["filename_base"],
        "total_amount": r["total_amount"],
        "total_formatted": r["total_formatted"],
        "amount_in_words": r["amount_in_words"],
        "status": r["status"],
        "error_message": r["error_message"],
        "page_count": r["page_count"],
        "has_pdf": bool(r["pdf_path"] and Path(r["pdf_path"]).is_file()),
        "payload": json.loads(r["payload_json"] or "{}"),
        "created_at": r["created_at"],
    }


def _sb_to_wo_doc(r: dict[str, Any]) -> dict[str, Any]:
    meta = r.get("metadata") or {}
    rec_data = (r.get("document_records") or {}).get("record_data") or {}
    return {
        "id": r["id"],
        "job_id": r["job_id"],
        "reference_number": r.get("reference_code") or "",
        "organization_name": r.get("display_name") or "",
        "filename_base": r["file_name"],
        "total_amount": float(meta.get("total_amount") or 0),
        "total_formatted": str(meta.get("total_formatted") or "0"),
        "amount_in_words": str(meta.get("amount_in_words") or ""),
        "status": r["status"],
        "error_message": r.get("error_message"),
        "page_count": r.get("page_count") or 0,
        "has_pdf": bool(r.get("file_path")),
        "payload": rec_data,
        "created_at": r["created_at"],
    }


@router.get("/health")
def wo_health() -> dict[str, Any]:
    rt = probe_runtime_readiness()
    wo_tmpl = rt["templates"]["work_order_pdf"]
    master_ok = bool(wo_tmpl["exists"])
    all_ok = master_ok and bool(rt["wo_assets_ok"])
    wo_ready = all_ok and bool(rt["pymupdf"]) and bool(rt["fonts_ok"])
    return {
        "status": "ok" if wo_ready else "degraded",
        "ready": wo_ready,
        "master_pdf_path": wo_tmpl["path"],
        "master_pdf_exists": master_ok,
        "master_pdf_size": wo_tmpl["size"],
        "assets_ok": rt["wo_assets_ok"],
        "assets": rt["wo_assets"],
        "pymupdf_ok": rt["pymupdf"],
        "carlito_fonts_ok": rt["fonts_ok"],
        "carlito_fonts": rt["fonts"],
        "defaults": WO_DEFAULT_DATA,
        "default_terms": DEFAULT_TERMS,
    }


@router.get("/terms-presets")
def wo_list_terms_presets() -> list[dict[str, Any]]:
    if check_supabase_tables():
        return supabase_repo.list_wo_presets()

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM wo_terms_presets ORDER BY is_default DESC, created_at DESC"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "terms_conditions": json.loads(r["terms_json"]),
            "is_default": bool(r["is_default"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


@router.post("/terms-presets")
def wo_save_terms_preset(req: TermsPresetCreate) -> dict[str, Any]:
    terms_data = [t.model_dump() for t in req.terms_conditions]
    if check_supabase_tables():
        try:
            return supabase_repo.create_wo_preset(req.name.strip(), terms_data)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not save preset: {exc}") from exc

    preset_id = uuid.uuid4().hex[:12]
    now = utc_now()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO wo_terms_presets(id, name, terms_json, is_default, created_at)
            VALUES (?, ?, ?, 0, ?)
            """,
            (preset_id, req.name.strip(), json.dumps(terms_data), now),
        )
    return {
        "id": preset_id,
        "name": req.name.strip(),
        "terms_conditions": terms_data,
        "is_default": False,
        "created_at": now,
    }


@router.delete("/terms-presets/{preset_id}")
def wo_delete_terms_preset(preset_id: str) -> dict[str, str]:
    if check_supabase_tables():
        try:
            supabase_repo.delete_wo_preset(preset_id)
            return {"status": "deleted"}
        except KeyError:
            raise HTTPException(status_code=404, detail="Preset not found.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    with get_conn() as conn:
        row = conn.execute("SELECT is_default FROM wo_terms_presets WHERE id = ?", (preset_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Preset not found.")
        if row["is_default"]:
            raise HTTPException(status_code=400, detail="Default Harvik preset cannot be deleted.")
        conn.execute("DELETE FROM wo_terms_presets WHERE id = ?", (preset_id,))
    return {"status": "deleted"}


@router.get("/template/preview")
def wo_template_preview() -> dict[str, Any]:
    if not WO_MASTER_PDF.is_file():
        raise HTTPException(status_code=404, detail="Harvik_WO_02.pdf master template not found.")
    return {"pages": render_pdf_pages_base64(WO_MASTER_PDF, dpi=130)}


@router.post("/calculate")
def wo_calculate(items: list[WorkOrderItemIn]) -> dict[str, Any]:
    total = Decimal("0")
    for it in items:
        cleaned = str(it.amount or "0").replace(",", "").replace("₹", "").strip()
        try:
            total += Decimal(cleaned or "0")
        except Exception:
            pass
    return {
        "total_amount": float(total),
        "total_formatted": format_indian_inr(total),
        "amount_in_words": indian_amount_in_words(total),
    }


@router.post("/preview")
def wo_preview(payload: WorkOrderPayload) -> dict[str, Any]:
    try:
        validate_work_order_assets(WO_MASTER_PDF, WO_ASSETS_DIR)
    except MissingWorkOrderAssetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    tmp_dir = TEMP_STORAGE_DIR / f"wo_prev_{uuid.uuid4().hex[:10]}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        out_pdf = tmp_dir / "wo_preview.pdf"
        res = render_work_order_pdf(
            payload.model_dump(),
            out_pdf,
            master_pdf=WO_MASTER_PDF,
            assets_dir=WO_ASSETS_DIR,
        )
        v = validate_pdf(out_pdf)
        return {
            "total_amount": res["total_amount"],
            "total_formatted": res["total_formatted"],
            "amount_in_words": res["amount_in_words"],
            "validation": v,
            "pages": render_pdf_pages_base64(out_pdf, dpi=130),
            "reference_pages": render_pdf_pages_base64(WO_MASTER_PDF, dpi=130),
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Work Order preview failed: {exc}") from exc
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@router.post("/parse-bulk")
async def wo_parse_bulk(file: UploadFile = File(...)) -> dict[str, Any]:
    orig = file.filename or "work_orders.csv"
    ext = Path(orig).suffix.lower()
    if ext not in ALLOWED_DATA_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file '{ext}'. Upload .csv or .xlsx.")
    content = await file.read()
    if not content or len(content) > MAX_DATA_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="Spreadsheet is empty or exceeds 20 MB.")

    try:
        parsed = parse_work_order_spreadsheet(content, orig)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse Work Order spreadsheet: {exc}") from exc

    max_rows = int(get_all_settings(mask_secret=True).get("max_bulk_records") or 500)
    if parsed["work_order_count"] > max_rows:
        raise HTTPException(
            status_code=400,
            detail=f"File contains {parsed['work_order_count']} Work Orders, exceeding configured limit of {max_rows}.",
        )
    return parsed


@router.post("/generate")
def wo_generate(req: WorkOrderGenerateReq) -> dict[str, Any]:
    try:
        validate_work_order_assets(WO_MASTER_PDF, WO_ASSETS_DIR)
    except MissingWorkOrderAssetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    records = [r.model_dump() for r in req.records]
    run_sync = len(records) == 1 and req.mode == "single"
    job_id = enqueue_work_order_job(records, mode=req.mode, run_sync=run_sync)

    if check_supabase_tables():
        job, _ = supabase_repo.get_job_with_documents(job_id)
        if run_sync and job and job.get("status") == "failed":
            raise HTTPException(
                status_code=500,
                detail=job.get("error_message") or "Work Order generation or Supabase persistence failed.",
            )
        return _sb_to_wo_job(job)

    with get_conn() as conn:
        job = conn.execute("SELECT * FROM wo_jobs WHERE id = ?", (job_id,)).fetchone()
    if run_sync and job and job["status"] == "failed":
        raise HTTPException(status_code=500, detail=job["error_message"] or "Work Order generation failed.")
    return _row_to_wo_job(job)


@router.get("/jobs")
def wo_list_jobs() -> list[dict[str, Any]]:
    if check_supabase_tables():
        return [_sb_to_wo_job(r) for r in supabase_repo.list_jobs("work_order")]

    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM wo_jobs ORDER BY created_at DESC").fetchall()
    return [_row_to_wo_job(r) for r in rows]


@router.get("/jobs/{job_id}")
def wo_get_job(job_id: str) -> dict[str, Any]:
    if check_supabase_tables():
        job, docs = supabase_repo.get_job_with_documents(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Work Order job not found.")
        return {"job": _sb_to_wo_job(job), "documents": [_sb_to_wo_doc(d) for d in docs]}

    with get_conn() as conn:
        job = conn.execute("SELECT * FROM wo_jobs WHERE id = ?", (job_id,)).fetchone()
        if not job:
            raise HTTPException(status_code=404, detail="Work Order job not found.")
        docs = conn.execute(
            "SELECT * FROM wo_documents WHERE job_id = ? ORDER BY created_at ASC", (job_id,)
        ).fetchall()
    return {"job": _row_to_wo_job(job), "documents": [_row_to_wo_doc(d) for d in docs]}


@router.post("/jobs/{job_id}/retry-failed")
def wo_retry_job(job_id: str) -> dict[str, Any]:
    count = retry_failed_work_order_job(job_id)
    if count == 0:
        raise HTTPException(status_code=400, detail="No failed Work Orders to retry.")
    return {"retried_count": count, "status": "running"}


@router.get("/jobs/{job_id}/download-zip")
def wo_download_zip(job_id: str, signed: bool = Query(False)):
    if check_supabase_tables():
        job, _ = supabase_repo.get_job_with_documents(job_id)
        if not job or not job.get("zip_pdf_path"):
            raise HTTPException(status_code=404, detail="Work Order ZIP archive not ready.")
        sp = job["zip_pdf_path"]
        fname = Path(sp).name
        if signed:
            return {"url": create_signed_download_url(BUCKET_GENERATED_ARCHIVES, sp, 3600, fname)}
        raw = download_bytes(BUCKET_GENERATED_ARCHIVES, sp)
        return Response(
            content=raw,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    with get_conn() as conn:
        job = conn.execute("SELECT zip_pdf_path FROM wo_jobs WHERE id = ?", (job_id,)).fetchone()
    if not job or not job["zip_pdf_path"] or not Path(job["zip_pdf_path"]).is_file():
        raise HTTPException(status_code=404, detail="Work Order ZIP archive not ready.")
    zp = Path(job["zip_pdf_path"])
    return FileResponse(path=zp, filename=zp.name, media_type="application/zip")


@router.delete("/jobs/{job_id}")
def wo_delete_job(job_id: str) -> dict[str, str]:
    if check_supabase_tables():
        if not supabase_repo.delete_job(job_id):
            raise HTTPException(status_code=404, detail="Work Order job not found.")
        return {"status": "deleted"}

    with get_conn() as conn:
        job = conn.execute("SELECT id FROM wo_jobs WHERE id = ?", (job_id,)).fetchone()
        if not job:
            raise HTTPException(status_code=404, detail="Work Order job not found.")
        conn.execute("DELETE FROM wo_jobs WHERE id = ?", (job_id,))
    shutil.rmtree(WO_GENERATED_STORAGE_DIR / job_id, ignore_errors=True)
    return {"status": "deleted"}


@router.get("/documents")
def wo_list_documents(search: str = Query(""), job_id: str = Query("")) -> list[dict[str, Any]]:
    if check_supabase_tables():
        rows = supabase_repo.list_generated_documents("work_order", search=search, job_id=job_id)
        return [_sb_to_wo_doc(r) for r in rows]

    sql = "SELECT * FROM wo_documents WHERE 1=1"
    params: list[Any] = []
    if job_id.strip():
        sql += " AND job_id = ?"
        params.append(job_id.strip())
    if search.strip():
        sql += " AND (LOWER(organization_name) LIKE ? OR LOWER(reference_number) LIKE ? OR LOWER(filename_base) LIKE ?)"
        term = f"%{search.strip().lower()}%"
        params.extend([term, term, term])
    sql += " ORDER BY created_at DESC LIMIT 500"
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_wo_doc(r) for r in rows]


@router.get("/documents/{doc_id}/preview")
def wo_preview_doc(doc_id: str) -> dict[str, Any]:
    if check_supabase_tables():
        row = supabase_repo.get_generated_document(doc_id)
        if not row or not row.get("file_path"):
            raise HTTPException(status_code=404, detail="Work Order PDF not found.")
        raw = download_bytes(BUCKET_GENERATED_DOCS, row["file_path"])
        return {
            "document": _sb_to_wo_doc(row),
            "pages": render_pdf_bytes_base64(raw, dpi=135),
        }

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM wo_documents WHERE id = ?", (doc_id,)).fetchone()
    if not row or not row["pdf_path"] or not Path(row["pdf_path"]).is_file():
        raise HTTPException(status_code=404, detail="Work Order PDF not found.")
    return {
        "document": _row_to_wo_doc(row),
        "pages": render_pdf_pages_base64(row["pdf_path"], dpi=135),
    }


@router.get("/documents/{doc_id}/download")
def wo_download_doc(doc_id: str, signed: bool = Query(False)):
    if check_supabase_tables():
        row = supabase_repo.get_generated_document(doc_id)
        if not row or not row.get("file_path"):
            raise HTTPException(status_code=404, detail="Work Order PDF not available.")
        fname = f"{row['file_name']}.pdf"
        if signed:
            return {"url": create_signed_download_url(BUCKET_GENERATED_DOCS, row["file_path"], 3600, fname)}
        raw = download_bytes(BUCKET_GENERATED_DOCS, row["file_path"])
        return Response(
            content=raw,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    with get_conn() as conn:
        row = conn.execute(
            "SELECT filename_base, pdf_path FROM wo_documents WHERE id = ?", (doc_id,)
        ).fetchone()
    if not row or not row["pdf_path"] or not Path(row["pdf_path"]).is_file():
        raise HTTPException(status_code=404, detail="Work Order PDF not available.")
    p = Path(row["pdf_path"])
    return FileResponse(path=p, filename=f"{row['filename_base']}.pdf", media_type="application/pdf")


@router.delete("/documents/{doc_id}")
def wo_delete_doc(doc_id: str) -> dict[str, str]:
    if check_supabase_tables():
        if not supabase_repo.delete_generated_document(doc_id):
            raise HTTPException(status_code=404, detail="Work Order not found.")
        return {"status": "deleted"}

    with get_conn() as conn:
        row = conn.execute("SELECT pdf_path FROM wo_documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Work Order not found.")
        conn.execute("DELETE FROM wo_documents WHERE id = ?", (doc_id,))
    if row["pdf_path"]:
        Path(row["pdf_path"]).unlink(missing_ok=True)
    return {"status": "deleted"}
