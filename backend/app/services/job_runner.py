"""
Background bulk generation runner, ZIP packager, and failed-record retry handler.
"""
from __future__ import annotations

import json
import re
import threading
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from ..config import ASSETS_DIR, GENERATED_STORAGE_DIR, IS_VERCEL
from ..database import get_all_settings, get_conn, utc_now
from .docx_engine import render_docx_from_template
from .pdf_converter import convert_batch_docx_to_pdf, validate_pdf
from .pdf_template_engine import render_pdf_from_pdf_template
from .template_builder import MissingBrandAssetError, validate_and_load_brand_assets

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="smartdoc-job")
_job_locks: dict[str, threading.Lock] = {}


def _safe_filename_part(text: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", str(text or "").strip()).strip("_")
    return cleaned[:60] if cleaned else fallback


def _build_unique_filename_base(prefix: str, candidate_name: str, idx: int, used: set[str]) -> str:
    safe_prefix = _safe_filename_part(prefix, "Document")
    safe_name = _safe_filename_part(candidate_name, f"Candidate_{idx + 1}")
    base = f"{safe_prefix}_{safe_name}"
    candidate = base
    suffix = 2
    while candidate.lower() in used:
        candidate = f"{base}_{suffix}"
        suffix += 1
    used.add(candidate.lower())
    return candidate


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


def _execute_job_documents(job_id: str, doc_ids: list[str]) -> None:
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

        # Pre-flight check for HARVIK permanent company brand assets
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
            # Direct PDF template rendering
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
            # DOCX template: 1) create personalized DOCX copies, 2) batch convert to PDF, 3) validate PDFs
            conversion_pairs: list[tuple[Path, Path]] = []
            pair_doc_map: list[sqlite3.Row] = []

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
    job_id = uuid.uuid4().hex
    now = utc_now()
    used_names: set[str] = set()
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
        _execute_job_documents(job_id, doc_ids)
    else:
        _executor.submit(_execute_job_documents, job_id, doc_ids)
    return job_id


def retry_failed_in_job(job_id: str) -> int:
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

    _executor.submit(_execute_job_documents, job_id, doc_ids)
    return len(doc_ids)
