"""
Independent background runner and ZIP packager for Work Order PDFs.
Supports Supabase PostgreSQL + private Storage buckets when tables are ready,
with automatic temporary file cleanup.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from ..config import IS_VERCEL, TEMP_STORAGE_DIR, WO_ASSETS_DIR, WO_GENERATED_STORAGE_DIR, WO_MASTER_PDF
from ..database import get_conn, utc_now
from .pdf_converter import validate_pdf
from .supabase_client import (
    BUCKET_GENERATED_ARCHIVES,
    BUCKET_GENERATED_DOCS,
    check_supabase_tables,
    delete_storage_objects,
    download_bytes,
    upload_file_with_retry,
)
from . import supabase_repo
from .work_order_engine import (
    MissingWorkOrderAssetError,
    render_work_order_pdf,
    validate_work_order_assets,
)

_wo_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="smartdoc-wo")
_wo_locks: dict[str, threading.Lock] = {}


def _safe_part(text: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", str(text or "").strip()).strip("_")
    return cleaned[:55] if cleaned else fallback


def _unique_wo_base(ref: str, org: str, idx: int, used: set[str]) -> str:
    ref_part = _safe_part(ref, f"WO_{idx + 1}")
    org_part = _safe_part(org, "Organization")[:28]
    unique_tag = uuid.uuid4().hex[:6]
    base = (
        f"WorkOrder_{ref_part}_{org_part}_{unique_tag}"
        if org_part
        else f"WorkOrder_{ref_part}_{unique_tag}"
    )
    cand = base
    n = 2
    while cand.lower() in used:
        cand = f"{base}_{n}"
        n += 1
    used.add(cand.lower())
    return cand


# ---------------- SUPABASE EXECUTION PATH ---------------- #

def _execute_supabase_wo_job(job_id: str, doc_rows: list[dict[str, Any]]) -> None:
    lock = _wo_locks.setdefault(job_id, threading.Lock())
    with lock:
        try:
            validate_work_order_assets(WO_MASTER_PDF, WO_ASSETS_DIR)
        except MissingWorkOrderAssetError as exc:
            msg = str(exc)
            for d in doc_rows:
                try:
                    supabase_repo.upsert_generated_doc(
                        {
                            "id": d["id"],
                            "job_id": job_id,
                            "record_id": d.get("record_id"),
                            "document_type": "work_order",
                            "display_name": d.get("display_name", ""),
                            "reference_code": d.get("reference_code", ""),
                            "file_name": d.get("file_name", d["id"]),
                            "file_path": "",
                            "status": "failed",
                            "error_message": msg,
                        }
                    )
                except Exception:
                    pass
            supabase_repo.refresh_job_status(job_id, error_message=msg, finalize=True)
            return

        tmp_dir = TEMP_STORAGE_DIR / f"sb_wo_{job_id}"
        pdf_dir = tmp_dir / "pdf"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        doc_errors: list[str] = []

        try:
            for d in doc_rows:
                payload = d.get("_payload") or (d.get("document_records") or {}).get("record_data") or {}
                pdf_out = pdf_dir / f"{d['file_name']}.pdf"
                sb_pdf: str | None = None
                try:
                    res = render_work_order_pdf(
                        payload,
                        pdf_out,
                        master_pdf=WO_MASTER_PDF,
                        assets_dir=WO_ASSETS_DIR,
                    )
                    v = validate_pdf(pdf_out)
                    sb_pdf = upload_file_with_retry(
                        BUCKET_GENERATED_DOCS,
                        f"work-orders/{job_id}/{d['file_name']}.pdf",
                        pdf_out,
                        "application/pdf",
                        upsert=False,
                    )
                    supabase_repo.upsert_generated_doc(
                        {
                            "id": d["id"],
                            "job_id": job_id,
                            "record_id": d.get("record_id"),
                            "document_type": "work_order",
                            "display_name": d.get("display_name", ""),
                            "reference_code": d.get("reference_code", ""),
                            "file_name": d["file_name"],
                            "file_path": sb_pdf,
                            "status": "completed",
                            "error_message": None,
                            "page_count": v["page_count"],
                            "metadata": {
                                "total_amount": res["total_amount"],
                                "total_formatted": res["total_formatted"],
                                "amount_in_words": res["amount_in_words"],
                            },
                        }
                    )
                except Exception as exc:
                    err_msg = f"Cloud upload/database persistence failed: {exc}"
                    doc_errors.append(err_msg)
                    if sb_pdf:
                        try:
                            delete_storage_objects(BUCKET_GENERATED_DOCS, [sb_pdf])
                        except Exception:
                            pass
                    try:
                        supabase_repo.upsert_generated_doc(
                            {
                                "id": d["id"],
                                "job_id": job_id,
                                "record_id": d.get("record_id"),
                                "document_type": "work_order",
                                "display_name": d.get("display_name", ""),
                                "reference_code": d.get("reference_code", ""),
                                "file_name": d["file_name"],
                                "file_path": "",
                                "status": "failed",
                                "error_message": err_msg,
                            }
                        )
                    except Exception:
                        pass
                supabase_repo.refresh_job_status(job_id)

            _, all_docs = supabase_repo.get_job_with_documents(job_id)
            completed = [d for d in all_docs if d["status"] == "completed"]
            zip_sb: str | None = None
            if completed:
                zp = tmp_dir / f"All_WorkOrders_{job_id[:8]}.zip"
                with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zout:
                    for d in completed:
                        local_p = pdf_dir / f"{d['file_name']}.pdf"
                        if local_p.is_file():
                            zout.write(local_p, arcname=f"{d['file_name']}.pdf")
                        elif d.get("file_path"):
                            zout.writestr(
                                f"{d['file_name']}.pdf",
                                download_bytes(BUCKET_GENERATED_DOCS, d["file_path"]),
                            )
                zip_sb = upload_file_with_retry(
                    BUCKET_GENERATED_ARCHIVES,
                    f"work-orders/{job_id}/All_WorkOrders_{job_id[:8]}.zip",
                    zp,
                    "application/zip",
                    upsert=True,
                )
            supabase_repo.refresh_job_status(
                job_id,
                zip_pdf_path=zip_sb,
                error_message=doc_errors[0] if doc_errors else None,
                finalize=True,
            )
        except Exception as exc:
            supabase_repo.refresh_job_status(
                job_id,
                error_message=doc_errors[0] if doc_errors else str(exc),
                finalize=True,
            )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------- LOCAL SQLITE FALLBACK PATH ---------------- #

def _package_wo_zip(job_id: str, job_dir: Path) -> str | None:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT filename_base, pdf_path FROM wo_documents WHERE job_id = ? AND status = 'completed'",
            (job_id,),
        ).fetchall()
    pdfs = [(r["filename_base"], Path(r["pdf_path"])) for r in rows if r["pdf_path"] and Path(r["pdf_path"]).is_file()]
    if not pdfs:
        return None
    zp = job_dir / f"All_WorkOrders_{job_id[:8]}.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zout:
        for base, p in pdfs:
            zout.write(p, arcname=f"{base}.pdf")
    return str(zp)


def _refresh_wo_job(job_id: str, zip_path: str | None = None, error_message: str | None = None, finalize: bool = False) -> None:
    with get_conn() as conn:
        c = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS ok,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS fail,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pend
            FROM wo_documents WHERE job_id = ?
            """,
            (job_id,),
        ).fetchone()
        total = c["total"] or 0
        ok = c["ok"] or 0
        fail = c["fail"] or 0
        pend = c["pend"] or 0

        if not finalize or pend > 0:
            status = "running"
            completed_at = None
        elif fail == 0 and ok == total and total > 0:
            status = "completed"
            completed_at = utc_now()
        elif ok > 0 and fail > 0:
            status = "partial"
            completed_at = utc_now()
        else:
            status = "failed"
            completed_at = utc_now()

        conn.execute(
            """
            UPDATE wo_jobs
            SET status = ?, total_count = ?, success_count = ?, failed_count = ?,
                zip_pdf_path = COALESCE(?, zip_pdf_path),
                error_message = COALESCE(?, error_message),
                completed_at = ?
            WHERE id = ?
            """,
            (status, total, ok, fail, zip_path, error_message, completed_at, job_id),
        )


def _execute_wo_job(job_id: str, doc_ids: list[str]) -> None:
    lock = _wo_locks.setdefault(job_id, threading.Lock())
    with lock:
        placeholders = ",".join("?" for _ in doc_ids)
        with get_conn() as conn:
            docs = conn.execute(
                f"SELECT * FROM wo_documents WHERE job_id = ? AND id IN ({placeholders}) ORDER BY created_at ASC",
                [job_id, *doc_ids],
            ).fetchall()

        if not docs:
            return

        try:
            validate_work_order_assets(WO_MASTER_PDF, WO_ASSETS_DIR)
        except MissingWorkOrderAssetError as exc:
            msg = str(exc)
            with get_conn() as conn:
                for d in docs:
                    conn.execute(
                        "UPDATE wo_documents SET status = 'failed', error_message = ? WHERE id = ?",
                        (msg, d["id"]),
                    )
            _refresh_wo_job(job_id, error_message=msg, finalize=True)
            return

        job_dir = WO_GENERATED_STORAGE_DIR / job_id
        pdf_dir = job_dir / "pdf"
        pdf_dir.mkdir(parents=True, exist_ok=True)

        for d in docs:
            payload = json.loads(d["payload_json"])
            pdf_out = pdf_dir / f"{d['filename_base']}.pdf"
            try:
                res = render_work_order_pdf(
                    payload,
                    pdf_out,
                    master_pdf=WO_MASTER_PDF,
                    assets_dir=WO_ASSETS_DIR,
                )
                v = validate_pdf(pdf_out)
                with get_conn() as conn:
                    conn.execute(
                        """
                        UPDATE wo_documents
                        SET pdf_path = ?, status = 'completed', error_message = NULL,
                            page_count = ?, total_amount = ?, total_formatted = ?, amount_in_words = ?
                        WHERE id = ?
                        """,
                        (
                            str(pdf_out),
                            v["page_count"],
                            res["total_amount"],
                            res["total_formatted"],
                            res["amount_in_words"],
                            d["id"],
                        ),
                    )
            except Exception as exc:
                with get_conn() as conn:
                    conn.execute(
                        "UPDATE wo_documents SET status = 'failed', error_message = ? WHERE id = ?",
                        (str(exc), d["id"]),
                    )
            _refresh_wo_job(job_id)

        zp = _package_wo_zip(job_id, job_dir)
        _refresh_wo_job(job_id, zip_path=zp, finalize=True)


def enqueue_work_order_job(
    records: list[dict[str, Any]],
    mode: str = "single",
    run_sync: bool = False,
) -> str:
    used: set[str] = set()

    if check_supabase_tables():
        items: list[dict[str, Any]] = []
        for idx, rec in enumerate(records):
            ref = str(rec.get("reference_number") or f"WO_{idx + 1}").strip()
            org = str(rec.get("organization_name") or f"Organization {idx + 1}").strip()
            fbase = _unique_wo_base(ref, org, idx, used)
            items.append(
                {
                    "payload": rec,
                    "display_name": org,
                    "reference_code": ref,
                    "file_name": fbase,
                    "metadata": {},
                }
            )
        job_id, created_docs = supabase_repo.create_job_bundle(
            document_type="work_order",
            template_id=supabase_repo.HARVIK_WO_UUID,
            template_name="HARVIK Work Order (Master)",
            mode=mode,
            items=items,
        )
        if run_sync or IS_VERCEL:
            _execute_supabase_wo_job(job_id, created_docs)
        else:
            _wo_executor.submit(_execute_supabase_wo_job, job_id, created_docs)
        return job_id

    job_id = uuid.uuid4().hex
    now = utc_now()
    doc_ids: list[str] = []

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO wo_jobs(id, mode, status, total_count, success_count, failed_count, created_at)
            VALUES (?, ?, 'running', ?, 0, 0, ?)
            """,
            (job_id, mode, len(records), now),
        )
        for idx, rec in enumerate(records):
            doc_id = uuid.uuid4().hex
            ref = str(rec.get("reference_number") or f"WO_{idx + 1}").strip()
            org = str(rec.get("organization_name") or f"Organization {idx + 1}").strip()
            fbase = _unique_wo_base(ref, org, idx, used)
            conn.execute(
                """
                INSERT INTO wo_documents(
                    id, job_id, reference_number, organization_name, filename_base,
                    payload_json, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (doc_id, job_id, ref, org, fbase, json.dumps(rec), now),
            )
            doc_ids.append(doc_id)

    if run_sync or IS_VERCEL:
        _execute_wo_job(job_id, doc_ids)
    else:
        _wo_executor.submit(_execute_wo_job, job_id, doc_ids)
    return job_id


def retry_failed_work_order_job(job_id: str) -> int:
    if check_supabase_tables():
        failed_docs = supabase_repo.reset_failed_docs(job_id)
        if not failed_docs:
            return 0
        if IS_VERCEL:
            _execute_supabase_wo_job(job_id, failed_docs)
        else:
            _wo_executor.submit(_execute_supabase_wo_job, job_id, failed_docs)
        return len(failed_docs)

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id FROM wo_documents WHERE job_id = ? AND status = 'failed'", (job_id,)
        ).fetchall()
        if not rows:
            return 0
        doc_ids = [r["id"] for r in rows]
        conn.execute(
            "UPDATE wo_documents SET status = 'pending', error_message = NULL WHERE job_id = ? AND status = 'failed'",
            (job_id,),
        )
        conn.execute(
            "UPDATE wo_jobs SET status = 'running', completed_at = NULL, error_message = NULL WHERE id = ?",
            (job_id,),
        )
    if IS_VERCEL:
        _execute_wo_job(job_id, doc_ids)
    else:
        _wo_executor.submit(_execute_wo_job, job_id, doc_ids)
    return len(doc_ids)
