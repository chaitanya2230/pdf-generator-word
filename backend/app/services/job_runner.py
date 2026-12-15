"""
Background bulk generation runner, ZIP packager, and failed-record retry handler
for Internship Offer Letters & Custom Templates.
Uses Supabase PostgreSQL + private Storage buckets when Supabase tables are ready,
cleaning up temporary local processing directories after upload.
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

from ..config import ASSETS_DIR, GENERATED_STORAGE_DIR, IS_VERCEL, TEMP_STORAGE_DIR, TEMPLATES_STORAGE_DIR
from ..database import get_all_settings, get_conn, utc_now
from .docx_engine import render_docx_from_template
from .pdf_converter import convert_batch_docx_to_pdf, validate_pdf
from .pdf_template_engine import render_pdf_from_pdf_template
from .supabase_client import (
    BUCKET_GENERATED_ARCHIVES,
    BUCKET_GENERATED_DOCS,
    BUCKET_MASTER_TEMPLATES,
    check_supabase_tables,
    delete_storage_objects,
    download_bytes,
    upload_file_with_retry,
)
from . import supabase_repo
from .template_builder import MissingBrandAssetError, validate_and_load_brand_assets

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="smartdoc-job")
_job_locks: dict[str, threading.Lock] = {}

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
ZIP_MIME = "application/zip"


def _safe_filename_part(text: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", str(text or "").strip()).strip("_")
    return cleaned[:60] if cleaned else fallback


def _build_unique_filename_base(prefix: str, candidate_name: str, idx: int, used: set[str]) -> str:
    safe_prefix = _safe_filename_part(prefix, "Document")
    safe_name = _safe_filename_part(candidate_name, f"Candidate_{idx + 1}")
    unique_tag = uuid.uuid4().hex[:6]
    base = f"{safe_prefix}_{safe_name}_{unique_tag}"
    candidate = base
    suffix = 2
    while candidate.lower() in used:
        candidate = f"{base}_{suffix}"
        suffix += 1
    used.add(candidate.lower())
    return candidate


# ---------------- SUPABASE EXECUTION PATH ---------------- #

def _resolve_template_local_copy(tmpl: dict[str, Any], tmp_dir: Path) -> Path:
    if tmpl.get("is_harvik_master"):
        local_master = TEMPLATES_STORAGE_DIR / "harvik_internship_master.docx"
        if local_master.is_file():
            return local_master
    storage_path = tmpl["file_path"]
    if Path(storage_path).is_file():
        return Path(storage_path)
    ext = ".pdf" if tmpl.get("kind") == "pdf" else ".docx"
    dst = tmp_dir / f"template_{tmpl['id']}{ext}"
    dst.write_bytes(download_bytes(BUCKET_MASTER_TEMPLATES, storage_path))
    return dst


def _execute_supabase_job(job_id: str, doc_rows: list[dict[str, Any]], template_id: str) -> None:
    lock = _job_locks.setdefault(job_id, threading.Lock())
    with lock:
        tmpl = supabase_repo.get_template(template_id)
        if not tmpl:
            supabase_repo.refresh_job_status(
                job_id, error_message="Template no longer exists.", finalize=True
            )
            return

        is_harvik = bool(tmpl.get("is_harvik_master"))
        if is_harvik:
            try:
                validate_and_load_brand_assets(ASSETS_DIR)
            except MissingBrandAssetError as exc:
                msg = str(exc)
                for d in doc_rows:
                    try:
                        supabase_repo.upsert_generated_doc(
                            {
                                "id": d["id"],
                                "job_id": job_id,
                                "record_id": d.get("record_id"),
                                "document_type": "internship",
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

        tmp_dir = TEMP_STORAGE_DIR / f"sb_job_{job_id}"
        docx_dir = tmp_dir / "docx"
        pdf_dir = tmp_dir / "pdf"
        docx_dir.mkdir(parents=True, exist_ok=True)
        pdf_dir.mkdir(parents=True, exist_ok=True)
        doc_errors: list[str] = []

        def _record_failed_doc(doc_row: dict[str, Any], err_msg: str, rollback_paths: list[str] | None = None) -> None:
            doc_errors.append(err_msg)
            if rollback_paths:
                try:
                    delete_storage_objects(BUCKET_GENERATED_DOCS, rollback_paths)
                except Exception:
                    pass
            try:
                supabase_repo.upsert_generated_doc(
                    {
                        "id": doc_row["id"],
                        "job_id": job_id,
                        "record_id": doc_row.get("record_id"),
                        "document_type": "internship",
                        "display_name": doc_row.get("display_name", ""),
                        "reference_code": doc_row.get("reference_code", ""),
                        "file_name": doc_row.get("file_name", doc_row["id"]),
                        "file_path": "",
                        "status": "failed",
                        "error_message": err_msg,
                    }
                )
            except Exception:
                pass

        try:
            tmpl_local = _resolve_template_local_copy(tmpl, tmp_dir)
            settings = get_all_settings(mask_secret=False)
            converter_mode = str(settings.get("converter_mode") or "auto")
            tmpl_kind = tmpl.get("kind", "docx")

            if tmpl_kind == "pdf":
                for d in doc_rows:
                    payload = d.get("_payload") or (d.get("document_records") or {}).get("record_data") or {}
                    pdf_out = pdf_dir / f"{d['file_name']}.pdf"
                    sb_pdf: str | None = None
                    try:
                        render_pdf_from_pdf_template(tmpl_local, pdf_out, payload)
                        v = validate_pdf(pdf_out)
                        sb_pdf = upload_file_with_retry(
                            BUCKET_GENERATED_DOCS,
                            f"internship/{job_id}/{d['file_name']}.pdf",
                            pdf_out,
                            PDF_MIME,
                            upsert=False,
                        )
                        supabase_repo.upsert_generated_doc(
                            {
                                "id": d["id"],
                                "job_id": job_id,
                                "record_id": d.get("record_id"),
                                "document_type": "internship",
                                "display_name": d.get("display_name", ""),
                                "reference_code": d.get("reference_code", ""),
                                "file_name": d["file_name"],
                                "file_path": sb_pdf,
                                "status": "completed",
                                "error_message": None,
                                "page_count": v["page_count"],
                                "metadata": d.get("metadata") or {},
                            }
                        )
                    except Exception as exc:
                        _record_failed_doc(d, f"Cloud persistence failed: {exc}", [sb_pdf] if sb_pdf else None)
                    supabase_repo.refresh_job_status(job_id)
            else:
                pairs: list[tuple[Path, Path]] = []
                pair_docs: list[dict[str, Any]] = []
                docx_storage_paths: dict[str, str] = {}

                for d in doc_rows:
                    payload = d.get("_payload") or (d.get("document_records") or {}).get("record_data") or {}
                    docx_out = docx_dir / f"{d['file_name']}.docx"
                    pdf_out = pdf_dir / f"{d['file_name']}.pdf"
                    sb_docx: str | None = None
                    try:
                        render_docx_from_template(
                            tmpl_local,
                            docx_out,
                            payload,
                            is_harvik_master=is_harvik,
                            assets_dir=ASSETS_DIR if is_harvik else None,
                        )
                        sb_docx = upload_file_with_retry(
                            BUCKET_GENERATED_DOCS,
                            f"internship/{job_id}/{d['file_name']}.docx",
                            docx_out,
                            DOCX_MIME,
                            upsert=False,
                        )
                        docx_storage_paths[d["id"]] = sb_docx
                        pairs.append((docx_out, pdf_out))
                        pair_docs.append(d)
                    except Exception as exc:
                        _record_failed_doc(d, f"Document/DOCX upload failed: {exc}", [sb_docx] if sb_docx else None)
                        supabase_repo.refresh_job_status(job_id)

                def on_done(idx: int, docx_p: Path, pdf_p: Path, err: str | None) -> None:
                    doc_row = pair_docs[idx]
                    sb_docx_path = docx_storage_paths.get(doc_row["id"])
                    if err:
                        _record_failed_doc(doc_row, err, [sb_docx_path] if sb_docx_path else None)
                    else:
                        sb_pdf: str | None = None
                        try:
                            v = validate_pdf(pdf_p)
                            sb_pdf = upload_file_with_retry(
                                BUCKET_GENERATED_DOCS,
                                f"internship/{job_id}/{doc_row['file_name']}.pdf",
                                pdf_p,
                                PDF_MIME,
                                upsert=False,
                            )
                            warn = (
                                f"Unreplaced placeholders found: {', '.join(v['unreplaced_placeholders'])}"
                                if v["unreplaced_placeholders"]
                                else None
                            )
                            supabase_repo.upsert_generated_doc(
                                {
                                    "id": doc_row["id"],
                                    "job_id": job_id,
                                    "record_id": doc_row.get("record_id"),
                                    "document_type": "internship",
                                    "display_name": doc_row.get("display_name", ""),
                                    "reference_code": doc_row.get("reference_code", ""),
                                    "file_name": doc_row["file_name"],
                                    "file_path": sb_pdf,
                                    "docx_path": sb_docx_path,
                                    "status": "completed",
                                    "error_message": warn,
                                    "page_count": v["page_count"],
                                    "metadata": doc_row.get("metadata") or {},
                                }
                            )
                        except Exception as exc:
                            rollback = [p for p in (sb_pdf, sb_docx_path) if p]
                            _record_failed_doc(doc_row, f"Cloud upload/database persistence failed: {exc}", rollback)
                    supabase_repo.refresh_job_status(job_id)

                try:
                    if pairs:
                        convert_batch_docx_to_pdf(pairs, mode=converter_mode, on_item_done=on_done)
                except Exception as exc:
                    handled_ids = set()
                    _, existing = supabase_repo.get_job_with_documents(job_id)
                    handled_ids = {r["id"] for r in existing}
                    for doc_row in pair_docs:
                        if doc_row["id"] not in handled_ids:
                            sb_docx_path = docx_storage_paths.get(doc_row["id"])
                            _record_failed_doc(doc_row, str(exc), [sb_docx_path] if sb_docx_path else None)

            # Package all completed PDFs & DOCX in this job (including any earlier completed docs on retry)
            _, all_docs = supabase_repo.get_job_with_documents(job_id)
            completed = [d for d in all_docs if d["status"] == "completed"]
            zip_pdf_sb: str | None = None
            zip_docx_sb: str | None = None

            if completed:
                zp = tmp_dir / f"All_PDFs_{job_id[:8]}.zip"
                has_pdf_any = False
                with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zout:
                    for d in completed:
                        local_p = pdf_dir / f"{d['file_name']}.pdf"
                        if local_p.is_file():
                            zout.write(local_p, arcname=f"{d['file_name']}.pdf")
                            has_pdf_any = True
                        elif d.get("file_path"):
                            zout.writestr(f"{d['file_name']}.pdf", download_bytes(BUCKET_GENERATED_DOCS, d["file_path"]))
                            has_pdf_any = True
                if has_pdf_any:
                    zip_pdf_sb = upload_file_with_retry(
                        BUCKET_GENERATED_ARCHIVES,
                        f"internship/{job_id}/All_PDFs_{job_id[:8]}.zip",
                        zp,
                        ZIP_MIME,
                        upsert=True,
                    )

                zd = tmp_dir / f"All_DOCX_{job_id[:8]}.zip"
                has_docx_any = False
                with zipfile.ZipFile(zd, "w", zipfile.ZIP_DEFLATED) as zout:
                    for d in completed:
                        local_d = docx_dir / f"{d['file_name']}.docx"
                        if local_d.is_file():
                            zout.write(local_d, arcname=f"{d['file_name']}.docx")
                            has_docx_any = True
                        elif d.get("docx_path"):
                            zout.writestr(f"{d['file_name']}.docx", download_bytes(BUCKET_GENERATED_DOCS, d["docx_path"]))
                            has_docx_any = True
                if has_docx_any:
                    zip_docx_sb = upload_file_with_retry(
                        BUCKET_GENERATED_ARCHIVES,
                        f"internship/{job_id}/All_DOCX_{job_id[:8]}.zip",
                        zd,
                        ZIP_MIME,
                        upsert=True,
                    )

            supabase_repo.refresh_job_status(
                job_id,
                zip_pdf_path=zip_pdf_sb,
                zip_docx_path=zip_docx_sb,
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

def _package_job_zips(job_id: str, job_dir: Path) -> tuple[str | None, str | None]:
    with get_conn() as conn:
        docs = conn.execute(
            "SELECT filename_base, pdf_path, docx_path, status FROM documents WHERE job_id = ? AND status = 'completed'",
            (job_id,),
        ).fetchall()

    zip_pdf_path: str | None = None
    zip_docx_path: str | None = None

    pdf_files = [
        (d["filename_base"], Path(d["pdf_path"]))
        for d in docs
        if d["pdf_path"] and Path(d["pdf_path"]).is_file()
    ]
    if pdf_files:
        zp = job_dir / f"All_PDFs_{job_id[:8]}.zip"
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zout:
            for base, p in pdf_files:
                zout.write(p, arcname=f"{base}.pdf")
        zip_pdf_path = str(zp)

    docx_files = [
        (d["filename_base"], Path(d["docx_path"]))
        for d in docs
        if d["docx_path"] and Path(d["docx_path"]).is_file()
    ]
    if docx_files:
        zd = job_dir / f"All_DOCX_{job_id[:8]}.zip"
        with zipfile.ZipFile(zd, "w", zipfile.ZIP_DEFLATED) as zout:
            for base, p in docx_files:
                zout.write(p, arcname=f"{base}.docx")
        zip_docx_path = str(zd)

    return zip_pdf_path, zip_docx_path


def _refresh_job_counts(
    job_id: str,
    zip_pdf_path: str | None = None,
    zip_docx_path: str | None = None,
    error_message: str | None = None,
    finalize: bool = False,
) -> None:
    with get_conn() as conn:
        counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS ok,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS fail,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pend
            FROM documents WHERE job_id = ?
            """,
            (job_id,),
        ).fetchone()
        total = counts["total"] or 0
        ok = counts["ok"] or 0
        fail = counts["fail"] or 0
        pend = counts["pend"] or 0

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
            UPDATE jobs
            SET status = ?, total_count = ?, success_count = ?, failed_count = ?,
                zip_pdf_path = COALESCE(?, zip_pdf_path),
                zip_docx_path = COALESCE(?, zip_docx_path),
                error_message = COALESCE(?, error_message),
                completed_at = ?
            WHERE id = ?
            """,
            (status, total, ok, fail, zip_pdf_path, zip_docx_path, error_message, completed_at, job_id),
        )


def _execute_local_job(job_id: str, doc_ids: list[str]) -> None:
    lock = _job_locks.setdefault(job_id, threading.Lock())
    with lock:
        with get_conn() as conn:
            job = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not job:
                return
            tmpl = conn.execute("SELECT * FROM templates WHERE id = ?", (job["template_id"],)).fetchone()
            if not tmpl:
                conn.execute(
                    "UPDATE jobs SET status = 'failed', error_message = ?, completed_at = ? WHERE id = ?",
                    ("Template no longer exists.", utc_now(), job_id),
                )
                return

            placeholders_clause = ",".join("?" for _ in doc_ids)
            docs = conn.execute(
                f"SELECT * FROM documents WHERE job_id = ? AND id IN ({placeholders_clause}) ORDER BY created_at ASC",
                [job_id, *doc_ids],
            ).fetchall()

        if not docs:
            return

        job_dir = GENERATED_STORAGE_DIR / job_id
        docx_dir = job_dir / "docx"
        pdf_dir = job_dir / "pdf"
        docx_dir.mkdir(parents=True, exist_ok=True)
        pdf_dir.mkdir(parents=True, exist_ok=True)

        settings = get_all_settings(mask_secret=False)
        converter_mode = str(settings.get("converter_mode") or "auto")
        is_harvik = bool(tmpl["is_harvik_master"])
        tmpl_path = Path(tmpl["file_path"])
        tmpl_kind = tmpl["kind"]

        if is_harvik:
            try:
                validate_and_load_brand_assets(ASSETS_DIR)
            except MissingBrandAssetError as exc:
                msg = str(exc)
                with get_conn() as conn:
                    for d in docs:
                        conn.execute(
                            "UPDATE documents SET status = 'failed', error_message = ? WHERE id = ?",
                            (msg, d["id"]),
                        )
                _refresh_job_counts(job_id, error_message=msg, finalize=True)
                return

        if tmpl_kind == "pdf":
            for d in docs:
                payload = json.loads(d["payload_json"])
                pdf_out = pdf_dir / f"{d['filename_base']}.pdf"
                try:
                    render_pdf_from_pdf_template(tmpl_path, pdf_out, payload)
                    v = validate_pdf(pdf_out)
                    with get_conn() as conn:
                        conn.execute(
                            "UPDATE documents SET pdf_path = ?, status = 'completed', error_message = NULL, page_count = ? WHERE id = ?",
                            (str(pdf_out), v["page_count"], d["id"]),
                        )
                except Exception as exc:
                    with get_conn() as conn:
                        conn.execute(
                            "UPDATE documents SET status = 'failed', error_message = ? WHERE id = ?",
                            (str(exc), d["id"]),
                        )
                _refresh_job_counts(job_id)
        else:
            conversion_pairs: list[tuple[Path, Path]] = []
            pair_doc_map: list[Any] = []

            for d in docs:
                payload = json.loads(d["payload_json"])
                docx_out = docx_dir / f"{d['filename_base']}.docx"
                pdf_out = pdf_dir / f"{d['filename_base']}.pdf"
                try:
                    render_docx_from_template(
                        tmpl_path,
                        docx_out,
                        payload,
                        is_harvik_master=is_harvik,
                        assets_dir=ASSETS_DIR if is_harvik else None,
                    )
                    with get_conn() as conn:
                        conn.execute(
                            "UPDATE documents SET docx_path = ? WHERE id = ?",
                            (str(docx_out), d["id"]),
                        )
                    conversion_pairs.append((docx_out, pdf_out))
                    pair_doc_map.append(d)
                except Exception as exc:
                    with get_conn() as conn:
                        conn.execute(
                            "UPDATE documents SET status = 'failed', error_message = ? WHERE id = ?",
                            (str(exc), d["id"]),
                        )
                    _refresh_job_counts(job_id)

            def on_converted(idx: int, docx_p: Path, pdf_p: Path, err: str | None) -> None:
                doc_row = pair_doc_map[idx]
                if err:
                    with get_conn() as conn:
                        conn.execute(
                            "UPDATE documents SET status = 'failed', error_message = ? WHERE id = ?",
                            (err, doc_row["id"]),
                        )
                else:
                    try:
                        v = validate_pdf(pdf_p)
                        warn = (
                            f"Unreplaced placeholders found: {', '.join(v['unreplaced_placeholders'])}"
                            if v["unreplaced_placeholders"]
                            else None
                        )
                        with get_conn() as conn:
                            conn.execute(
                                "UPDATE documents SET pdf_path = ?, status = 'completed', error_message = ?, page_count = ? WHERE id = ?",
                                (str(pdf_p), warn, v["page_count"], doc_row["id"]),
                            )
                    except Exception as exc:
                        with get_conn() as conn:
                            conn.execute(
                                "UPDATE documents SET status = 'failed', error_message = ? WHERE id = ?",
                                (str(exc), doc_row["id"]),
                            )
                _refresh_job_counts(job_id)

            try:
                convert_batch_docx_to_pdf(conversion_pairs, mode=converter_mode, on_item_done=on_converted)
            except Exception as exc:
                for doc_row in pair_doc_map:
                    with get_conn() as conn:
                        cur = conn.execute("SELECT status FROM documents WHERE id = ?", (doc_row["id"],)).fetchone()
                        if cur and cur["status"] == "pending":
                            conn.execute(
                                "UPDATE documents SET status = 'failed', error_message = ? WHERE id = ?",
                                (str(exc), doc_row["id"]),
                            )
                _refresh_job_counts(job_id, error_message=str(exc))

        zip_pdf, zip_docx = _package_job_zips(job_id, job_dir)
        _refresh_job_counts(job_id, zip_pdf_path=zip_pdf, zip_docx_path=zip_docx, finalize=True)


def enqueue_generation_job(
    *,
    template_id: str,
    template_name: str,
    mode: str,
    records: list[dict[str, str]],
    filename_prefix: str = "Internship_Offer",
    run_sync: bool = False,
) -> str:
    used_names: set[str] = set()

    if check_supabase_tables():
        items: list[dict[str, Any]] = []
        for idx, rec in enumerate(records):
            cname = str(rec.get("candidate_name") or rec.get("name") or f"Candidate {idx + 1}").strip()
            oref = str(rec.get("offer_reference") or "").strip()
            fbase = _build_unique_filename_base(filename_prefix, cname, idx, used_names)
            items.append(
                {
                    "payload": rec,
                    "display_name": cname,
                    "reference_code": oref,
                    "file_name": fbase,
                    "metadata": {},
                }
            )
        job_id, created_docs = supabase_repo.create_job_bundle(
            document_type="internship",
            template_id=template_id,
            template_name=template_name,
            mode=mode,
            items=items,
        )
        if run_sync or IS_VERCEL:
            _execute_supabase_job(job_id, created_docs, template_id)
        else:
            _executor.submit(_execute_supabase_job, job_id, created_docs, template_id)
        return job_id

    job_id = uuid.uuid4().hex
    now = utc_now()
    doc_ids: list[str] = []

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO jobs(id, template_id, template_name, mode, status, total_count, success_count, failed_count, created_at)
            VALUES (?, ?, ?, ?, 'running', ?, 0, 0, ?)
            """,
            (job_id, template_id, template_name, mode, len(records), now),
        )
        for idx, rec in enumerate(records):
            doc_id = uuid.uuid4().hex
            cname = str(rec.get("candidate_name") or rec.get("name") or f"Candidate {idx + 1}").strip()
            oref = str(rec.get("offer_reference") or "").strip()
            fbase = _build_unique_filename_base(filename_prefix, cname, idx, used_names)
            conn.execute(
                """
                INSERT INTO documents(id, job_id, template_id, candidate_name, offer_reference, filename_base, payload_json, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (doc_id, job_id, template_id, cname, oref, fbase, json.dumps(rec), now),
            )
            doc_ids.append(doc_id)

    if run_sync or IS_VERCEL:
        _execute_local_job(job_id, doc_ids)
    else:
        _executor.submit(_execute_local_job, job_id, doc_ids)
    return job_id


def retry_failed_in_job(job_id: str) -> int:
    if check_supabase_tables():
        job, _ = supabase_repo.get_job_with_documents(job_id)
        if not job:
            return 0
        failed_docs = supabase_repo.reset_failed_docs(job_id)
        if not failed_docs:
            return 0
        if IS_VERCEL:
            _execute_supabase_job(job_id, failed_docs, job["template_id"])
        else:
            _executor.submit(_execute_supabase_job, job_id, failed_docs, job["template_id"])
        return len(failed_docs)

    with get_conn() as conn:
        failed_rows = conn.execute(
            "SELECT id FROM documents WHERE job_id = ? AND status = 'failed'",
            (job_id,),
        ).fetchall()
        if not failed_rows:
            return 0
        doc_ids = [r["id"] for r in failed_rows]
        conn.execute(
            "UPDATE documents SET status = 'pending', error_message = NULL WHERE job_id = ? AND status = 'failed'",
            (job_id,),
        )
        conn.execute(
            "UPDATE jobs SET status = 'running', completed_at = NULL, error_message = NULL WHERE id = ?",
            (job_id,),
        )

    if IS_VERCEL:
        _execute_local_job(job_id, doc_ids)
    else:
        _executor.submit(_execute_local_job, job_id, doc_ids)
    return len(doc_ids)
