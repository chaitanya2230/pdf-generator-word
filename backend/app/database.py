from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import DB_PATH, DEFAULT_SETTINGS


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS templates (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL,
                file_path TEXT NOT NULL,
                preview_pdf_path TEXT,
                is_harvik_master INTEGER NOT NULL DEFAULT 0,
                placeholders_json TEXT NOT NULL DEFAULT '[]',
                pdf_fields_json TEXT NOT NULL DEFAULT '[]',
                page_count INTEGER NOT NULL DEFAULT 0,
                file_size INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                template_id TEXT NOT NULL,
                template_name TEXT NOT NULL,
                mode TEXT NOT NULL,
                status TEXT NOT NULL,
                total_count INTEGER NOT NULL DEFAULT 0,
                success_count INTEGER NOT NULL DEFAULT 0,
                failed_count INTEGER NOT NULL DEFAULT 0,
                zip_pdf_path TEXT,
                zip_docx_path TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL,
                completed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                template_id TEXT NOT NULL,
                candidate_name TEXT NOT NULL,
                offer_reference TEXT NOT NULL DEFAULT '',
                filename_base TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                docx_path TEXT,
                pdf_path TEXT,
                status TEXT NOT NULL,
                error_message TEXT,
                page_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_docs_job ON documents(job_id);
            CREATE INDEX IF NOT EXISTS idx_docs_name ON documents(candidate_name);

            CREATE TABLE IF NOT EXISTS wo_jobs (
                id TEXT PRIMARY KEY,
                mode TEXT NOT NULL,
                status TEXT NOT NULL,
                total_count INTEGER NOT NULL DEFAULT 0,
                success_count INTEGER NOT NULL DEFAULT 0,
                failed_count INTEGER NOT NULL DEFAULT 0,
                zip_pdf_path TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL,
                completed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS wo_documents (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                reference_number TEXT NOT NULL DEFAULT '',
                organization_name TEXT NOT NULL DEFAULT '',
                filename_base TEXT NOT NULL,
                total_amount REAL NOT NULL DEFAULT 0,
                total_formatted TEXT NOT NULL DEFAULT '0',
                amount_in_words TEXT NOT NULL DEFAULT '',
                payload_json TEXT NOT NULL DEFAULT '{}',
                pdf_path TEXT,
                status TEXT NOT NULL,
                error_message TEXT,
                page_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY(job_id) REFERENCES wo_jobs(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_wo_docs_job ON wo_documents(job_id);
            CREATE INDEX IF NOT EXISTS idx_wo_docs_org ON wo_documents(organization_name);

            CREATE TABLE IF NOT EXISTS wo_terms_presets (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                terms_json TEXT NOT NULL,
                is_default INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            """
        )
        for key, val in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value_json) VALUES (?, ?)",
                (key, json.dumps(val)),
            )
        default_terms_preset = [
            {
                "kind": "numbered",
                "label": "Project Duration:",
                "text": "180 Days (extendable up to 365 days, if required).",
            },
            {
                "kind": "numbered",
                "label": "Payment Terms:",
                "text": "100% on completion of project.",
            },
        ]
        conn.execute(
            """
            INSERT OR IGNORE INTO wo_terms_presets(id, name, terms_json, is_default, created_at)
            VALUES ('default-harvik-wo', 'Harvik Standard (Default)', ?, 1, ?)
            """,
            (json.dumps(default_terms_preset), utc_now()),
        )


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def get_all_settings(mask_secret: bool = True) -> dict[str, Any]:
    from .services.supabase_client import check_supabase_tables
    from .services import supabase_repo

    if check_supabase_tables():
        try:
            result = supabase_repo.get_app_settings(DEFAULT_SETTINGS)
        except Exception:
            result = dict(DEFAULT_SETTINGS)
    else:
        with get_conn() as conn:
            rows = conn.execute("SELECT key, value_json FROM settings").fetchall()
        result = dict(DEFAULT_SETTINGS)
        for row in rows:
            result[row["key"]] = json.loads(row["value_json"])

    if mask_secret:
        raw_key = str(result.get("ai_api_key") or "")
        result["ai_api_key_configured"] = bool(raw_key)
        result["ai_api_key"] = (
            f"{raw_key[:4]}••••{raw_key[-4:]}" if len(raw_key) >= 10 else ("••••" if raw_key else "")
        )
    return result


def update_settings(updates: dict[str, Any]) -> dict[str, Any]:
    from .services.supabase_client import check_supabase_tables
    from .services import supabase_repo

    if check_supabase_tables():
        supabase_repo.update_app_settings(updates, set(DEFAULT_SETTINGS.keys()))
        return get_all_settings(mask_secret=True)

    with get_conn() as conn:
        for key, val in updates.items():
            if val is None or key not in DEFAULT_SETTINGS:
                continue
            if key == "ai_api_key" and "••••" in str(val):
                continue
            conn.execute(
                "INSERT INTO settings(key, value_json) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
                (key, json.dumps(val)),
            )
    return get_all_settings(mask_secret=True)
