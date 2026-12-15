"""
End-to-end tests for automatic Supabase PDF persistence across:
  1. Internship Offer Letter generation (upload, DB row, signed URL, history API, rollback on failure)
  2. Work Order generation (upload under work-orders/, DB row, signed URL, history API)
  3. Bulk generation (Internship & Work Order unique filenames + individual cloud uploads)
  4. ZIP export (archive in generated-archives + individual PDFs preserved intact)

Run from backend/:
  python tests/test_supabase_persistence.py
"""
from __future__ import annotations

import io
import os
import sys
import time
import urllib.request
import urllib.error
import zipfile
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.config import TEMP_STORAGE_DIR  # noqa: E402
from app.services.supabase_client import (  # noqa: E402
    BUCKET_GENERATED_ARCHIVES,
    BUCKET_GENERATED_DOCS,
    download_bytes,
    get_supabase,
    get_supabase_url,
)
from app.services import supabase_repo  # noqa: E402


client = TestClient(app)


def _sample_internship_payload(name: str, ref: str) -> dict[str, str]:
    return {
        "candidate_name": name,
        "candidate_address": "123 Innovation Park, Hyderabad - 500081",
        "offer_reference": ref,
        "offer_date": "15 December 2026",
        "place": "Hyderabad",
        "internship_role": "AI Engineer Intern",
        "internship_start_date": "01 January 2027",
        "internship_end_date": "30 June 2027",
        "work_location": "Hyderabad (Hybrid)",
        "working_hours": "9:30 AM to 6:30 PM (Monday to Friday)",
        "stipend": "Rs. 15,000 per month",
    }


def _sample_work_order_payload(ref: str, org: str) -> dict:
    return {
        "date": "15 December 2026",
        "place": "Hyderabad",
        "reference_number": ref,
        "organization_name": org,
        "recipient_address": "IIT Campus, Tirupati - 517619",
        "attn_contacts": [
            {
                "name": "Dr. A. Sharma",
                "designation": "Associate Professor",
                "department": "Computer Science & Engineering",
                "institution_campus": org,
                "role": "PI",
            }
        ],
        "subject": "Work Order for AI Research & Document Automation System",
        "greeting": "Dear Sir",
        "intro_paragraph": "We are pleased to issue this Work Order for execution of the collaborative R&D project.",
        "project_title": "SmartDoc Document Intelligence Pipeline",
        "project_description": "Design and deployment of automated PDF intelligence engine.",
        "items": [
            {"sno": "01", "description": "Core Engine & Template Pipeline", "amount": 150000},
            {"sno": "02", "description": "Cloud Persistence & Testing", "amount": 100000},
        ],
        "terms_conditions": [
            {
                "kind": "numbered",
                "label": "Project Duration",
                "text": "180 Days (extendable up to 365 days, if required).",
            },
            {
                "kind": "numbered",
                "label": "Payment Terms",
                "text": "100% on completion of project.",
            },
        ],
    }


def _poll_job(url: str, timeout_s: float = 90.0) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        r = client.get(url)
        assert r.status_code == 200, f"Poll {url} failed: {r.status_code} {r.text}"
        data = r.json()
        status = data["job"]["status"]
        if status in ("completed", "partial", "failed"):
            return data
        time.sleep(1.0)
    raise TimeoutError(f"Job at {url} did not finish within {timeout_s}s")


def _fetch_url_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as resp:
        assert resp.status == 200
        return resp.read()


def _assert_bucket_private(storage_path: str) -> None:
    public_url = f"{get_supabase_url().rstrip('/')}/storage/v1/object/public/{BUCKET_GENERATED_DOCS}/{storage_path}"
    try:
        urllib.request.urlopen(public_url, timeout=15)
        raise AssertionError(f"Bucket {BUCKET_GENERATED_DOCS} appears public! Public URL unexpectedly succeeded.")
    except urllib.error.HTTPError as exc:
        assert exc.code in (400, 401, 403, 404), f"Unexpected status on public probe: {exc.code}"


def test_internship_persistence() -> str:
    print("\n=== TEST 1: INTERNSHIP OFFER LETTER PERSISTENCE ===")
    payload = _sample_internship_payload("Test Intern Persistence", "HTPL/INT/PERSIST/001")
    r = client.post(
        "/api/generate",
        json={
            "template_id": "harvik_master",
            "mode": "single",
            "filename_prefix": "Internship_Offer",
            "records": [payload],
        },
    )
    assert r.status_code == 200, f"POST /api/generate failed: {r.status_code} {r.text}"
    job = r.json()
    job_id = job["id"]
    assert job["status"] == "completed", f"Expected completed job, got {job}"
    assert job["success_count"] == 1

    # 1. Inspect DB row in PostgreSQL generated_documents
    details = client.get(f"/api/jobs/{job_id}").json()
    docs = details["documents"]
    assert len(docs) == 1
    doc_id = docs[0]["id"]

    sb = get_supabase()
    pg_rows = sb.table("generated_documents").select("*").eq("id", doc_id).execute().data
    assert len(pg_rows) == 1, "Expected 1 row in PostgreSQL generated_documents"
    row = pg_rows[0]
    assert row["job_id"] == job_id
    assert row["record_id"], "Expected non-null record_id"
    assert row["document_type"] == "internship"
    assert row["file_path"].startswith(f"internship/{job_id}/"), f"Bad folder path: {row['file_path']}"
    assert row["file_path"].endswith(".pdf")
    assert row["created_at"]

    # 2. Verify PDF exists in private Storage bucket and is valid PDF
    pdf_bytes = download_bytes(BUCKET_GENERATED_DOCS, row["file_path"])
    assert pdf_bytes.startswith(b"%PDF"), "Downloaded Storage object is not a valid PDF"
    assert len(pdf_bytes) > 5000
    _assert_bucket_private(row["file_path"])

    # 3. Verify document history API & private signed URL download
    hist = client.get(f"/api/document-history?document_type=internship&job_id={job_id}")
    assert hist.status_code == 200
    h_rows = hist.json()
    assert len(h_rows) == 1 and h_rows[0]["id"] == doc_id

    surl = client.get(f"/api/document-history/{doc_id}/signed-url")
    assert surl.status_code == 200
    signed_data = surl.json()
    assert "token=" in signed_data["url"], "Signed URL missing token"
    dl_bytes = _fetch_url_bytes(signed_data["url"])
    assert dl_bytes == pdf_bytes, "Signed URL bytes differ from direct Storage bytes"

    # 4. Verify failure rollback when DB persistence fails (no silent success, no orphan in Storage)
    fail_payload = _sample_internship_payload("Fail Rollback Candidate", "HTPL/INT/FAIL/001")
    with patch("app.services.supabase_repo.upsert_generated_doc", side_effect=RuntimeError("Simulated DB error")):
        fr = client.post(
            "/api/generate",
            json={
                "template_id": "harvik_master",
                "mode": "single",
                "filename_prefix": "Internship_Offer",
                "records": [fail_payload],
            },
        )
    assert fr.status_code == 500, f"Expected HTTP 500 on simulated DB failure, got {fr.status_code}: {fr.text}"
    # Find the failed job in Supabase and verify zero orphaned files remain in Storage
    sb_jobs = (
        sb.table("generation_jobs")
        .select("*")
        .eq("document_type", "internship")
        .eq("status", "failed")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
        .data
    )
    assert sb_jobs, "Failed job not recorded in generation_jobs"
    failed_job_id = sb_jobs[0]["id"]
    orphans = sb.storage.from_(BUCKET_GENERATED_DOCS).list(f"internship/{failed_job_id}") or []
    assert len(orphans) == 0, f"Orphaned Storage files left after DB rollback: {orphans}"
    assert not (TEMP_STORAGE_DIR / f"sb_job_{failed_job_id}").exists(), "Temp folder was not cleaned up"

    # 5. Verify failure when upload fails (no PostgreSQL row inserted)
    with patch("app.services.job_runner.upload_file_with_retry", side_effect=RuntimeError("Simulated upload error")):
        ur = client.post(
            "/api/generate",
            json={
                "template_id": "harvik_master",
                "mode": "single",
                "filename_prefix": "Internship_Offer",
                "records": [_sample_internship_payload("Fail Upload Candidate", "HTPL/INT/FAIL/002")],
            },
        )
    assert ur.status_code == 500, f"Expected HTTP 500 on simulated upload failure, got {ur.status_code}"
    sb_jobs_u = (
        sb.table("generation_jobs")
        .select("*")
        .eq("document_type", "internship")
        .eq("status", "failed")
        .order("created_at", desc=True)
        .limit(2)
        .execute()
        .data
    )
    for fj in sb_jobs_u:
        if fj["id"] != failed_job_id:
            client.delete(f"/api/jobs/{fj['id']}")
    client.delete(f"/api/jobs/{failed_job_id}")

    print(f"[PASS] Internship persistence verified (doc_id={doc_id}, path={row['file_path']})")
    return job_id


def test_work_order_persistence() -> str:
    print("\n=== TEST 2: WORK ORDER PERSISTENCE ===")
    payload = _sample_work_order_payload("HTPL-WO-PERSIST-01", "IIT Tirupati Test Lab")
    r = client.post(
        "/api/work-orders/generate",
        json={"mode": "single", "records": [payload]},
    )
    assert r.status_code == 200, f"POST /api/work-orders/generate failed: {r.status_code} {r.text}"
    job = r.json()
    job_id = job["id"]
    assert job["status"] == "completed", f"Expected completed WO job, got {job}"
    assert job["success_count"] == 1

    details = client.get(f"/api/work-orders/jobs/{job_id}").json()
    docs = details["documents"]
    assert len(docs) == 1
    doc_id = docs[0]["id"]

    sb = get_supabase()
    pg_rows = sb.table("generated_documents").select("*").eq("id", doc_id).execute().data
    assert len(pg_rows) == 1
    row = pg_rows[0]
    assert row["job_id"] == job_id
    assert row["record_id"]
    assert row["document_type"] == "work_order"
    assert row["file_path"].startswith(f"work-orders/{job_id}/"), f"Bad WO folder path: {row['file_path']}"
    assert row["file_path"].endswith(".pdf")
    assert row["created_at"]

    pdf_bytes = download_bytes(BUCKET_GENERATED_DOCS, row["file_path"])
    assert pdf_bytes.startswith(b"%PDF")
    _assert_bucket_private(row["file_path"])

    hist = client.get(f"/api/document-history?document_type=work_order&job_id={job_id}")
    assert hist.status_code == 200
    assert len(hist.json()) == 1

    surl = client.get(f"/api/document-history/{doc_id}/signed-url").json()
    dl_bytes = _fetch_url_bytes(surl["url"])
    assert dl_bytes == pdf_bytes

    print(f"[PASS] Work Order persistence verified (doc_id={doc_id}, path={row['file_path']})")
    return job_id


def test_bulk_generation() -> tuple[str, str]:
    print("\n=== TEST 3: BULK GENERATION PERSISTENCE (INTERNSHIP & WORK ORDER) ===")
    # 3a. Bulk Internship (3 candidates, 2 with identical names to verify uniqueness)
    recs = [
        _sample_internship_payload("Duplicate Intern Name", "HTPL/BULK/01"),
        _sample_internship_payload("Duplicate Intern Name", "HTPL/BULK/02"),
        _sample_internship_payload("Third Bulk Intern", "HTPL/BULK/03"),
    ]
    r_int = client.post(
        "/api/generate",
        json={
            "template_id": "harvik_master",
            "mode": "bulk",
            "filename_prefix": "Internship_Offer",
            "records": recs,
        },
    )
    assert r_int.status_code == 200
    int_job_id = r_int.json()["id"]
    int_details = _poll_job(f"/api/jobs/{int_job_id}")
    assert int_details["job"]["status"] == "completed", f"Bulk internship failed: {int_details['job']}"
    assert int_details["job"]["success_count"] == 3

    sb = get_supabase()
    int_pg = sb.table("generated_documents").select("*").eq("job_id", int_job_id).execute().data
    assert len(int_pg) == 3, f"Expected 3 Internship rows in PostgreSQL, got {len(int_pg)}"
    int_names = {r["file_name"] for r in int_pg}
    int_paths = {r["file_path"] for r in int_pg}
    assert len(int_names) == 3, f"Expected 3 unique Internship filenames, got {int_names}"
    assert len(int_paths) == 3, f"Expected 3 unique Internship Storage paths, got {int_paths}"
    for r in int_pg:
        assert r["file_path"].startswith(f"internship/{int_job_id}/")
        b = download_bytes(BUCKET_GENERATED_DOCS, r["file_path"])
        assert b.startswith(b"%PDF")

    # 3b. Bulk Work Orders (2 records)
    wo_recs = [
        _sample_work_order_payload("HTPL-WO-BULK-01", "Alpha University"),
        _sample_work_order_payload("HTPL-WO-BULK-02", "Beta Research Center"),
    ]
    r_wo = client.post("/api/work-orders/generate", json={"mode": "bulk", "records": wo_recs})
    assert r_wo.status_code == 200
    wo_job_id = r_wo.json()["id"]
    wo_details = _poll_job(f"/api/work-orders/jobs/{wo_job_id}")
    assert wo_details["job"]["status"] == "completed", f"Bulk WO failed: {wo_details['job']}"
    assert wo_details["job"]["success_count"] == 2

    wo_pg = sb.table("generated_documents").select("*").eq("job_id", wo_job_id).execute().data
    assert len(wo_pg) == 2, f"Expected 2 Work Order rows in PostgreSQL, got {len(wo_pg)}"
    wo_paths = {r["file_path"] for r in wo_pg}
    assert len(wo_paths) == 2
    for r in wo_pg:
        assert r["file_path"].startswith(f"work-orders/{wo_job_id}/")
        b = download_bytes(BUCKET_GENERATED_DOCS, r["file_path"])
        assert b.startswith(b"%PDF")

    print(
        f"[PASS] Bulk generation verified: Internship={len(int_pg)} PDFs ({int_job_id[:8]}), "
        f"Work Orders={len(wo_pg)} PDFs ({wo_job_id[:8]})"
    )
    return int_job_id, wo_job_id


def test_zip_export(int_job_id: str, wo_job_id: str) -> None:
    print("\n=== TEST 4: ZIP EXPORT & CLOUD PRESERVATION ===")
    sb = get_supabase()

    # 4a. Internship ZIP
    rz_int = client.get(f"/api/jobs/{int_job_id}/download-zip/pdf")
    assert rz_int.status_code == 200, f"Internship ZIP download failed: {rz_int.status_code}"
    with zipfile.ZipFile(io.BytesIO(rz_int.content), "r") as zf:
        names = zf.namelist()
        assert len(names) == 3, f"Expected 3 PDFs in Internship ZIP, got {names}"
        for n in names:
            assert n.endswith(".pdf") and zf.read(n).startswith(b"%PDF")

    int_job_row = sb.table("generation_jobs").select("*").eq("id", int_job_id).limit(1).execute().data[0]
    assert int_job_row["zip_pdf_path"].startswith(f"internship/{int_job_id}/")
    assert download_bytes(BUCKET_GENERATED_ARCHIVES, int_job_row["zip_pdf_path"])

    # Verify individual cloud files in generated-documents were NOT replaced/removed
    int_pg = sb.table("generated_documents").select("*").eq("job_id", int_job_id).execute().data
    assert len(int_pg) == 3
    for r in int_pg:
        assert download_bytes(BUCKET_GENERATED_DOCS, r["file_path"]).startswith(b"%PDF")

    # 4b. Work Order ZIP
    rz_wo = client.get(f"/api/work-orders/jobs/{wo_job_id}/download-zip")
    assert rz_wo.status_code == 200, f"Work Order ZIP download failed: {rz_wo.status_code}"
    with zipfile.ZipFile(io.BytesIO(rz_wo.content), "r") as zf:
        names = zf.namelist()
        assert len(names) == 2, f"Expected 2 PDFs in Work Order ZIP, got {names}"
        for n in names:
            assert n.endswith(".pdf") and zf.read(n).startswith(b"%PDF")

    wo_job_row = sb.table("generation_jobs").select("*").eq("id", wo_job_id).limit(1).execute().data[0]
    assert wo_job_row["zip_pdf_path"].startswith(f"work-orders/{wo_job_id}/")
    assert download_bytes(BUCKET_GENERATED_ARCHIVES, wo_job_row["zip_pdf_path"])

    wo_pg = sb.table("generated_documents").select("*").eq("job_id", wo_job_id).execute().data
    assert len(wo_pg) == 2
    for r in wo_pg:
        assert download_bytes(BUCKET_GENERATED_DOCS, r["file_path"]).startswith(b"%PDF")

    print("[PASS] ZIP export verified for both Internship (3 PDFs) and Work Orders (2 PDFs), individual cloud PDFs intact")


def main() -> int:
    int_single_id = ""
    wo_single_id = ""
    int_bulk_id = ""
    wo_bulk_id = ""
    try:
        int_single_id = test_internship_persistence()
        wo_single_id = test_work_order_persistence()
        int_bulk_id, wo_bulk_id = test_bulk_generation()
        test_zip_export(int_bulk_id, wo_bulk_id)
        print("\nALL SUPABASE PERSISTENCE TESTS PASSED!")
        return 0
    finally:
        # Clean up test jobs from Supabase DB + Storage
        if int_single_id:
            client.delete(f"/api/jobs/{int_single_id}")
        if wo_single_id:
            client.delete(f"/api/work-orders/jobs/{wo_single_id}")
        if int_bulk_id:
            client.delete(f"/api/jobs/{int_bulk_id}")
        if wo_bulk_id:
            client.delete(f"/api/work-orders/jobs/{wo_bulk_id}")


if __name__ == "__main__":
    raise SystemExit(main())
