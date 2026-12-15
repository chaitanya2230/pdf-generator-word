"""
Independent background runner and ZIP packager for Work Order PDFs.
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

from ..config import IS_VERCEL, WO_ASSETS_DIR, WO_GENERATED_STORAGE_DIR, WO_MASTER_PDF
from ..database import get_conn, utc_now
from .pdf_converter import validate_pdf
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
    base = f"WorkOrder_{ref_part}_{org_part}" if org_part else f"WorkOrder_{ref_part}"
    cand = base
    n = 2
    while cand.lower() in used:
        cand = f"{base}_{n}"
        n += 1
    used.add(cand.lower())
    return cand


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
    job_id = uuid.uuid4().hex
    now = utc_now()
    used: set[str] = set()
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
    _wo_executor.submit(_execute_wo_job, job_id, doc_ids)
    return len(doc_ids)
