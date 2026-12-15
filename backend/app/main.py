"""
SmartDoc – AI-Powered Bulk Document & PDF Generator (FastAPI Backend)
No authentication required: opens directly to Dashboard & workspaces.
"""
from __future__ import annotations

import json
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import (
    ALLOWED_DATA_EXTENSIONS,
    ALLOWED_TEMPLATE_EXTENSIONS,
    ASSETS_DIR,
    DB_PATH,
    GENERATED_STORAGE_DIR,
    HARVIK_DEFAULT_VALUES,
    HARVIK_PLACEHOLDER_LABELS,
    HARVIK_REFERENCE_PDF,
    HARVIK_SOURCE_DOCX,
    IS_VERCEL,
    MAX_DATA_FILE_SIZE_BYTES,
    MAX_TEMPLATE_SIZE_BYTES,
    PROJECT_ROOT,
    STORAGE_DIR,
    TEMP_STORAGE_DIR,
    TEMPLATES_STORAGE_DIR,
    WO_GENERATED_STORAGE_DIR,
)
from .database import get_all_settings, get_conn, init_db, update_settings, utc_now
from .models import (
    AIMappingRequest,
    DocumentOut,
    GenerateRequest,
    JobOut,
    PreviewRequest,
    SettingsUpdate,
    TemplateOut,
)
from .routers.work_orders import router as work_orders_router
from .services.ai_service import suggest_column_mapping
from .services.data_importer import parse_spreadsheet_bytes
from .services.docx_engine import inspect_docx_template, render_docx_from_template
from .services.job_runner import enqueue_generation_job, retry_failed_in_job
from .services.pdf_converter import (
    convert_docx_to_pdf,
    detect_available_engines,
    render_pdf_pages_base64,
    validate_pdf,
)
from .services.pdf_template_engine import inspect_pdf_template, render_pdf_from_pdf_template
from .services.template_builder import (
    MissingBrandAssetError,
    REQUIRED_BRAND_ASSETS,
    build_harvik_master_template,
    validate_and_load_brand_assets,
)

HARVIK_TEMPLATE_ID = "harvik-internship-master"


def _ensure_harvik_master_template() -> None:
    """Register the HARVIK internship master template as the first built-in template."""
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id, file_path FROM templates WHERE id = ?", (HARVIK_TEMPLATE_ID,)
        ).fetchone()

    target_docx = TEMPLATES_STORAGE_DIR / "harvik_internship_master.docx"
    preview_pdf = TEMPLATES_STORAGE_DIR / "harvik_internship_master_preview.pdf"

    if HARVIK_SOURCE_DOCX.is_file():
        # Rebuild master template if missing (never modifying NK_INTERNSHIP.docx)
        if not target_docx.is_file():
            try:
                build_harvik_master_template(HARVIK_SOURCE_DOCX, target_docx, assets_dir=ASSETS_DIR)
            except MissingBrandAssetError:
                return
        info = inspect_docx_template(target_docx)
        if not preview_pdf.is_file() and HARVIK_REFERENCE_PDF.is_file():
            shutil.copy2(HARVIK_REFERENCE_PDF, preview_pdf)

        page_count = 3
        if preview_pdf.is_file():
            try:
                page_count = validate_pdf(preview_pdf)["page_count"]
            except Exception:
                pass

        with get_conn() as conn:
            if not existing:
                conn.execute(
                    """
                    INSERT INTO templates(
                        id, name, description, kind, file_path, preview_pdf_path,
                        is_harvik_master, placeholders_json, page_count, file_size, created_at
                    ) VALUES (?, ?, ?, 'docx', ?, ?, 1, ?, ?, ?, ?)
                    """,
                    (
                        HARVIK_TEMPLATE_ID,
                        "HARVIK Internship Offer Letter (Master)",
                        "Official HarvikTechnologies Private Limited 3-page internship offer letter combining NK_INTERNSHIP.docx design assets with complete NK_INTERNSHIP.pdf contractual content.",
                        str(target_docx),
                        str(preview_pdf) if preview_pdf.is_file() else None,
                        json.dumps(info["placeholders"]),
                        page_count,
                        target_docx.stat().st_size,
                        utc_now(),
                    ),
                )


def _ensure_ready() -> None:
    for d in (STORAGE_DIR, TEMPLATES_STORAGE_DIR, GENERATED_STORAGE_DIR, WO_GENERATED_STORAGE_DIR, TEMP_STORAGE_DIR):
        d.mkdir(parents=True, exist_ok=True)
    if not DB_PATH.is_file():
        init_db()
    _ensure_harvik_master_template()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    _ensure_harvik_master_template()
    yield


app = FastAPI(
    title="SmartDoc – Bulk PDF Generator",
    description="AI-Powered Bulk Document & PDF Generator preserving exact company DOCX/PDF templates.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def _ensure_initialized_mw(request, call_next):
    if not DB_PATH.is_file():
        _ensure_ready()
    return await call_next(request)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(work_orders_router)


def _row_to_template(r) -> TemplateOut:
    return TemplateOut(
        id=r["id"],
        name=r["name"],
        description=r["description"],
        kind=r["kind"],
        is_harvik_master=bool(r["is_harvik_master"]),
        placeholders=json.loads(r["placeholders_json"]),
        page_count=r["page_count"] or 0,
        file_size=r["file_size"] or 0,
        created_at=r["created_at"],
        preview_available=bool(r["preview_pdf_path"] and Path(r["preview_pdf_path"]).is_file()) or r["kind"] == "pdf",
    )


def _row_to_job(r) -> JobOut:
    return JobOut(
        id=r["id"],
        template_id=r["template_id"],
        template_name=r["template_name"],
        mode=r["mode"],
        status=r["status"],
        total_count=r["total_count"],
        success_count=r["success_count"],
        failed_count=r["failed_count"],
        has_zip_pdf=bool(r["zip_pdf_path"] and Path(r["zip_pdf_path"]).is_file()),
        has_zip_docx=bool(r["zip_docx_path"] and Path(r["zip_docx_path"]).is_file()),
        error_message=r["error_message"],
        created_at=r["created_at"],
        completed_at=r["completed_at"],
    )


def _row_to_doc(r) -> DocumentOut:
    return DocumentOut(
        id=r["id"],
        job_id=r["job_id"],
        template_id=r["template_id"],
        candidate_name=r["candidate_name"],
        offer_reference=r["offer_reference"] or "",
        filename_base=r["filename_base"],
        status=r["status"],
        error_message=r["error_message"],
        page_count=r["page_count"] or 0,
        has_pdf=bool(r["pdf_path"] and Path(r["pdf_path"]).is_file()),
        has_docx=bool(r["docx_path"] and Path(r["docx_path"]).is_file()),
        payload=json.loads(r["payload_json"] or "{}"),
        created_at=r["created_at"],
    )


@app.get("/api/health")
def health() -> dict[str, Any]:
    assets_status: dict[str, Any] = {}
    all_assets_ok = True
    for key, fname in REQUIRED_BRAND_ASSETS.items():
        p = ASSETS_DIR / fname
        exists = p.is_file() and p.stat().st_size > 0
        if not exists:
            all_assets_ok = False
        assets_status[key] = {"filename": fname, "exists": exists, "size": p.stat().st_size if exists else 0}
    return {
        "status": "ok",
        "engines": detect_available_engines(),
        "brand_assets_ok": all_assets_ok,
        "brand_assets": assets_status,
        "harvik_defaults": HARVIK_DEFAULT_VALUES,
        "placeholder_labels": HARVIK_PLACEHOLDER_LABELS,
    }


@app.get("/api/dashboard")
def dashboard() -> dict[str, Any]:
    with get_conn() as conn:
        total_pdfs = (
            conn.execute("SELECT COUNT(*) FROM documents WHERE status = 'completed'").fetchone()[0] or 0
        )
        total_templates = conn.execute("SELECT COUNT(*) FROM templates").fetchone()[0] or 0
        total_jobs = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] or 0
        failed_docs = (
            conn.execute("SELECT COUNT(*) FROM documents WHERE status = 'failed'").fetchone()[0] or 0
        )
        recent_jobs = [
            _row_to_job(r)
            for r in conn.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT 6").fetchall()
        ]
        recent_docs = [
            _row_to_doc(r)
            for r in conn.execute(
                "SELECT * FROM documents ORDER BY created_at DESC LIMIT 8"
            ).fetchall()
        ]
    return {
        "stats": {
            "total_pdfs": total_pdfs,
            "total_templates": total_templates,
            "total_jobs": total_jobs,
            "failed_docs": failed_docs,
        },
        "recent_jobs": recent_jobs,
        "recent_documents": recent_docs,
        "engines": detect_available_engines(),
    }


# ---------------- TEMPLATES ---------------- #

@app.get("/api/templates", response_model=list[TemplateOut])
def list_templates() -> list[TemplateOut]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM templates ORDER BY is_harvik_master DESC, created_at DESC"
        ).fetchall()
    return [_row_to_template(r) for r in rows]


@app.post("/api/templates/upload", response_model=TemplateOut)
async def upload_template(
    file: UploadFile = File(...),
    name: str = Form(""),
    description: str = Form(""),
) -> TemplateOut:
    orig_name = file.filename or "template"
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_TEMPLATE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: .docx, .pdf",
        )

    content = await file.read()
    if not content or len(content) > MAX_TEMPLATE_SIZE_BYTES:
        raise HTTPException(
            status_code=400,
            detail="Template file is empty or exceeds the 25 MB upload limit.",
        )

    tmpl_id = uuid.uuid4().hex[:12]
    safe_stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in Path(orig_name).stem).strip("_") or "template"
    saved_path = TEMPLATES_STORAGE_DIR / f"{tmpl_id}_{safe_stem}{ext}"
    saved_path.write_bytes(content)

    preview_pdf_path: Path | None = None
    try:
        if ext == ".docx":
            info = inspect_docx_template(saved_path)
            # Generate preview PDF on upload if an engine is available
            settings = get_all_settings(mask_secret=False)
            cand_pdf = TEMPLATES_STORAGE_DIR / f"{tmpl_id}_preview.pdf"
            try:
                convert_docx_to_pdf(saved_path, cand_pdf, mode=str(settings.get("converter_mode") or "auto"))
                preview_pdf_path = cand_pdf
                page_count = validate_pdf(cand_pdf)["page_count"]
            except Exception:
                page_count = 1
        else:
            info = inspect_pdf_template(saved_path)
            preview_pdf_path = saved_path
            page_count = info.get("page_count", 1)
    except Exception as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Invalid template file: {exc}") from exc

    display_name = name.strip() or Path(orig_name).stem
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO templates(
                id, name, description, kind, file_path, preview_pdf_path,
                is_harvik_master, placeholders_json, page_count, file_size, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
            """,
            (
                tmpl_id,
                display_name,
                description.strip(),
                ext.lstrip("."),
                str(saved_path),
                str(preview_pdf_path) if preview_pdf_path else None,
                json.dumps(info["placeholders"]),
                page_count,
                len(content),
                utc_now(),
            ),
        )
        row = conn.execute("SELECT * FROM templates WHERE id = ?", (tmpl_id,)).fetchone()
    return _row_to_template(row)


@app.get("/api/templates/{template_id}/inspect")
def inspect_template_endpoint(template_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Template not found.")

    p = Path(row["file_path"])
    if not p.is_file():
        raise HTTPException(status_code=404, detail="Template file missing on disk.")

    details = inspect_docx_template(p) if row["kind"] == "docx" else inspect_pdf_template(p)

    # Render page thumbnails for template preview
    pages: list[dict] = []
    prev_pdf = Path(row["preview_pdf_path"]) if row["preview_pdf_path"] else None
    if prev_pdf and prev_pdf.is_file():
        pages = render_pdf_pages_base64(prev_pdf, dpi=115)

    return {
        "template": _row_to_template(row),
        "details": details,
        "preview_pages": pages,
        "default_values": HARVIK_DEFAULT_VALUES if row["is_harvik_master"] else {},
        "placeholder_labels": HARVIK_PLACEHOLDER_LABELS,
    }


@app.get("/api/templates/harvik/reference-pages")
def get_harvik_reference_pages() -> dict[str, Any]:
    if not HARVIK_REFERENCE_PDF.is_file():
        raise HTTPException(status_code=404, detail="NK_INTERNSHIP.pdf reference file not found.")
    return {"pages": render_pdf_pages_base64(HARVIK_REFERENCE_PDF, dpi=120)}


@app.delete("/api/templates/{template_id}")
def delete_template(template_id: str) -> dict[str, str]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Template not found.")
        if row["is_harvik_master"]:
            raise HTTPException(
                status_code=400,
                detail="The primary HARVIK master template cannot be deleted.",
            )
        conn.execute("DELETE FROM templates WHERE id = ?", (template_id,))

    for col in ("file_path", "preview_pdf_path"):
        if row[col]:
            Path(row[col]).unlink(missing_ok=True)
    return {"status": "deleted"}


# ---------------- DATA IMPORT & AI MAPPING ---------------- #

@app.post("/api/data/parse")
async def parse_data_file(
    file: UploadFile = File(...),
    template_id: str = Form(...),
) -> dict[str, Any]:
    orig_name = file.filename or "data.csv"
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_DATA_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported spreadsheet '{ext}'. Upload .csv, .xlsx, or .xls.",
        )

    content = await file.read()
    if not content or len(content) > MAX_DATA_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File is empty or exceeds 20 MB.")

    with get_conn() as conn:
        tmpl = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
    if not tmpl:
        raise HTTPException(status_code=404, detail="Template not found.")

    placeholders = json.loads(tmpl["placeholders_json"])
    defaults = HARVIK_DEFAULT_VALUES if tmpl["is_harvik_master"] else {}

    try:
        parsed = parse_spreadsheet_bytes(content, orig_name, placeholders, defaults=defaults)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse spreadsheet: {exc}") from exc

    settings = get_all_settings(mask_secret=True)
    max_rows = int(settings.get("max_bulk_records") or 500)
    if parsed["row_count"] > max_rows:
        raise HTTPException(
            status_code=400,
            detail=f"Spreadsheet has {parsed['row_count']} rows, exceeding configured limit of {max_rows}. Adjust limit in Settings if needed.",
        )

    return parsed


@app.post("/api/ai/suggest-mapping")
async def ai_suggest_mapping(req: AIMappingRequest) -> dict[str, Any]:
    settings = get_all_settings(mask_secret=False)
    return await suggest_column_mapping(req.columns, req.placeholders, req.sample_rows, settings)


# ---------------- LIVE PREVIEW ---------------- #

@app.post("/api/preview/sample")
def generate_live_sample_preview(req: PreviewRequest) -> dict[str, Any]:
    with get_conn() as conn:
        tmpl = conn.execute("SELECT * FROM templates WHERE id = ?", (req.template_id,)).fetchone()
    if not tmpl:
        raise HTTPException(status_code=404, detail="Template not found.")

    is_harvik = bool(tmpl["is_harvik_master"])
    if is_harvik:
        try:
            validate_and_load_brand_assets(ASSETS_DIR)
        except MissingBrandAssetError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    preview_id = uuid.uuid4().hex[:10]
    tmp_dir = TEMP_STORAGE_DIR / f"preview_{preview_id}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        sample_pdf = tmp_dir / "sample_preview.pdf"
        if tmpl["kind"] == "pdf":
            _, count = render_pdf_from_pdf_template(tmpl["file_path"], sample_pdf, req.record)
        else:
            sample_docx = tmp_dir / "sample_preview.docx"
            _, count = render_docx_from_template(
                tmpl["file_path"],
                sample_docx,
                req.record,
                is_harvik_master=is_harvik,
                assets_dir=ASSETS_DIR if is_harvik else None,
            )
            settings = get_all_settings(mask_secret=False)
            convert_docx_to_pdf(
                sample_docx,
                sample_pdf,
                mode=str(settings.get("converter_mode") or "auto"),
            )

        validation = validate_pdf(sample_pdf)
        pages = render_pdf_pages_base64(sample_pdf, dpi=130)
        ref_pages = (
            render_pdf_pages_base64(HARVIK_REFERENCE_PDF, dpi=130)
            if is_harvik and HARVIK_REFERENCE_PDF.is_file()
            else []
        )
        return {
            "replacements": count,
            "validation": validation,
            "pages": pages,
            "reference_pages": ref_pages,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Preview generation failed: {exc}") from exc
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------- GENERATION JOBS ---------------- #

@app.post("/api/generate", response_model=JobOut)
def start_generation(req: GenerateRequest) -> JobOut:
    with get_conn() as conn:
        tmpl = conn.execute("SELECT * FROM templates WHERE id = ?", (req.template_id,)).fetchone()
    if not tmpl:
        raise HTTPException(status_code=404, detail="Template not found.")

    settings = get_all_settings(mask_secret=True)
    max_bulk = int(settings.get("max_bulk_records") or 500)
    if len(req.records) > max_bulk:
        raise HTTPException(
            status_code=400,
            detail=f"Requested {len(req.records)} documents, exceeding max limit of {max_bulk}.",
        )

    if tmpl["is_harvik_master"]:
        try:
            validate_and_load_brand_assets(ASSETS_DIR)
        except MissingBrandAssetError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Run synchronously for single-doc quick generate so user gets instant ready result,
    # or asynchronously in background for multi/bulk jobs.
    run_sync = len(req.records) == 1 and req.mode == "single"
    job_id = enqueue_generation_job(
        template_id=tmpl["id"],
        template_name=tmpl["name"],
        mode=req.mode,
        records=req.records,
        filename_prefix=req.filename_prefix,
        run_sync=run_sync,
    )
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return _row_to_job(row)


@app.get("/api/jobs", response_model=list[JobOut])
def list_jobs() -> list[JobOut]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()
    return [_row_to_job(r) for r in rows]


@app.get("/api/jobs/{job_id}")
def get_job_details(job_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        job = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        docs = conn.execute(
            "SELECT * FROM documents WHERE job_id = ? ORDER BY created_at ASC", (job_id,)
        ).fetchall()
    return {
        "job": _row_to_job(job),
        "documents": [_row_to_doc(d) for d in docs],
    }


@app.post("/api/jobs/{job_id}/retry-failed")
def retry_job_failed(job_id: str) -> dict[str, Any]:
    count = retry_failed_in_job(job_id)
    if count == 0:
        raise HTTPException(status_code=400, detail="No failed records to retry in this job.")
    return {"retried_count": count, "status": "running"}


@app.get("/api/jobs/{job_id}/download-zip/{kind}")
def download_job_zip(job_id: str, kind: str):
    if kind not in ("pdf", "docx"):
        raise HTTPException(status_code=400, detail="kind must be 'pdf' or 'docx'")
    col = "zip_pdf_path" if kind == "pdf" else "zip_docx_path"
    with get_conn() as conn:
        job = conn.execute(f"SELECT {col} FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not job or not job[col] or not Path(job[col]).is_file():
        raise HTTPException(status_code=404, detail="ZIP archive not available yet.")
    zp = Path(job[col])
    return FileResponse(path=zp, filename=zp.name, media_type="application/zip")


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str) -> dict[str, str]:
    with get_conn() as conn:
        job = conn.execute("SELECT id FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
    shutil.rmtree(GENERATED_STORAGE_DIR / job_id, ignore_errors=True)
    return {"status": "deleted"}


# ---------------- GENERATED DOCUMENTS ---------------- #

@app.get("/api/documents", response_model=list[DocumentOut])
def list_documents(search: str = Query(""), job_id: str = Query("")) -> list[DocumentOut]:
    sql = "SELECT * FROM documents WHERE 1=1"
    params: list[Any] = []
    if job_id.strip():
        sql += " AND job_id = ?"
        params.append(job_id.strip())
    if search.strip():
        sql += " AND (LOWER(candidate_name) LIKE ? OR LOWER(offer_reference) LIKE ? OR LOWER(filename_base) LIKE ?)"
        term = f"%{search.strip().lower()}%"
        params.extend([term, term, term])
    sql += " ORDER BY created_at DESC LIMIT 500"

    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_doc(r) for r in rows]


@app.get("/api/documents/{doc_id}/preview")
def preview_generated_document(doc_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if not row or not row["pdf_path"] or not Path(row["pdf_path"]).is_file():
        raise HTTPException(status_code=404, detail="Generated PDF not found.")
    return {
        "document": _row_to_doc(row),
        "pages": render_pdf_pages_base64(row["pdf_path"], dpi=135),
    }


@app.get("/api/documents/{doc_id}/download/{kind}")
def download_document(doc_id: str, kind: str):
    if kind not in ("pdf", "docx"):
        raise HTTPException(status_code=400, detail="kind must be 'pdf' or 'docx'")
    col = "pdf_path" if kind == "pdf" else "docx_path"
    with get_conn() as conn:
        row = conn.execute(f"SELECT filename_base, {col} FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if not row or not row[col] or not Path(row[col]).is_file():
        raise HTTPException(status_code=404, detail=f"{kind.upper()} file not available.")
    p = Path(row[col])
    media_type = (
        "application/pdf"
        if kind == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return FileResponse(path=p, filename=f"{row['filename_base']}.{kind}", media_type=media_type)


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str) -> dict[str, str]:
    with get_conn() as conn:
        row = conn.execute("SELECT pdf_path, docx_path FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found.")
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    for col in ("pdf_path", "docx_path"):
        if row[col]:
            Path(row[col]).unlink(missing_ok=True)
    return {"status": "deleted"}


# ---------------- SETTINGS ---------------- #

@app.get("/api/settings")
def read_settings() -> dict[str, Any]:
    return {
        **get_all_settings(mask_secret=True),
        "engines": detect_available_engines(),
    }


@app.put("/api/settings")
def write_settings(payload: SettingsUpdate) -> dict[str, Any]:
    updated = update_settings(payload.model_dump(exclude_none=True))
    return {
        **updated,
        "engines": detect_available_engines(),
    }


# Serve built frontend bundle locally (on Vercel, static assets are served by CDN via vercel.json)
_FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
if _FRONTEND_DIST.is_dir() and not IS_VERCEL:
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")
