"""
Excel/CSV bulk data importer using Pandas & OpenPyXL.
Detects column names, auto-maps columns to template placeholders,
validates missing values, and flags duplicate records.
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any

try:
    import pandas as pd  # type: ignore
except ImportError:
    pd = None

import openpyxl

# Heuristic alias dictionary for automatic column-to-placeholder mapping
COLUMN_ALIASES: dict[str, list[str]] = {
    "candidate_name": [
        "candidate_name", "name", "student", "student_name", "candidate",
        "full_name", "intern_name", "applicant", "applicant_name",
    ],
    "candidate_address": [
        "candidate_address", "address", "location_address", "residential_address",
        "home_address", "city_address", "city",
    ],
    "offer_reference": [
        "offer_reference", "reference", "ref", "offer_ref", "ref_no",
        "reference_number", "offer_id", "id",
    ],
    "offer_date": [
        "offer_date", "date", "letter_date", "issue_date", "issued_date",
    ],
    "place": [
        "place", "office_city", "issue_place",
    ],
    "internship_role": [
        "internship_role", "role", "position", "designation", "title", "job_title",
    ],
    "internship_start_date": [
        "internship_start_date", "start_date", "joining_date", "from_date", "start",
    ],
    "internship_end_date": [
        "internship_end_date", "end_date", "completion_date", "to_date", "end",
    ],
    "work_location": [
        "work_location", "work_mode", "location", "office_location", "mode",
    ],
    "working_hours": [
        "working_hours", "hours", "timings", "shift", "work_hours",
    ],
    "stipend": [
        "stipend", "salary", "pay", "compensation", "allowance", "monthly_stipend",
    ],
}


def _normalize_col(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def auto_map_columns(columns: list[str], placeholders: list[str]) -> dict[str, str]:
    """
    Return a mapping {placeholder: source_column_name} for detected columns.
    """
    norm_to_col = {_normalize_col(c): c for c in columns}
    mapping: dict[str, str] = {}
    used_cols: set[str] = set()

    # Pass 1: exact normalized match
    for ph in placeholders:
        nph = _normalize_col(ph)
        if nph in norm_to_col and norm_to_col[nph] not in used_cols:
            mapping[ph] = norm_to_col[nph]
            used_cols.add(norm_to_col[nph])

    # Pass 2: alias match
    for ph in placeholders:
        if ph in mapping:
            continue
        aliases = COLUMN_ALIASES.get(ph, [_normalize_col(ph)])
        for alias in aliases:
            if alias in norm_to_col and norm_to_col[alias] not in used_cols:
                mapping[ph] = norm_to_col[alias]
                used_cols.add(norm_to_col[alias])
                break

    # Pass 3: substring match
    for ph in placeholders:
        if ph in mapping:
            continue
        nph = _normalize_col(ph)
        for ncol, orig_col in norm_to_col.items():
            if orig_col in used_cols:
                continue
            if nph in ncol or ncol in nph:
                mapping[ph] = orig_col
                used_cols.add(orig_col)
                break

    return mapping


def read_tabular_rows(content: bytes, filename: str) -> tuple[list[str], list[dict[str, str]]]:
    """Read CSV/XLSX into (columns, cleaned_rows) using pandas if installed, else stdlib csv / openpyxl."""
    ext = Path(filename).suffix.lower()
    if pd is not None and ext in (".csv", ".xlsx", ".xls"):
        buf = io.BytesIO(content)
        if ext == ".csv":
            df = pd.read_csv(buf, dtype=str, keep_default_na=False)
        else:
            df = pd.read_excel(buf, dtype=str, keep_default_na=False, engine="openpyxl" if ext == ".xlsx" else None)
        df.columns = [str(c).strip() for c in df.columns]
        df = df.apply(lambda col: col.map(lambda v: str(v).strip() if v is not None else ""))
        df = df[df.apply(lambda r: any(bool(v) for v in r), axis=1)].reset_index(drop=True)
        return list(df.columns), df.to_dict(orient="records")

    if ext == ".csv":
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(text))
        all_rows = list(reader)
        if not all_rows:
            return [], []
        columns = [str(c).strip() for c in all_rows[0]]
        rows: list[dict[str, str]] = []
        for raw in all_rows[1:]:
            rec = {columns[i]: (str(raw[i]).strip() if i < len(raw) else "") for i in range(len(columns))}
            if any(rec.values()):
                rows.append(rec)
        return columns, rows

    if ext == ".xlsx":
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        iter_rows = ws.iter_rows(values_only=True)
        try:
            header = next(iter_rows)
        except StopIteration:
            return [], []
        columns = [str(c or "").strip() for c in header]
        rows = []
        for raw in iter_rows:
            rec = {
                columns[i]: (str(raw[i]).strip() if i < len(raw) and raw[i] is not None else "")
                for i in range(len(columns))
            }
            if any(rec.values()):
                rows.append(rec)
        wb.close()
        return columns, rows

    raise ValueError(f"Unsupported spreadsheet format '{ext}'. Please upload .csv or .xlsx.")


def parse_spreadsheet_bytes(
    content: bytes,
    filename: str,
    placeholders: list[str],
    defaults: dict[str, str] | None = None,
) -> dict[str, Any]:
    columns, rows = read_tabular_rows(content, filename)
    mapping = auto_map_columns(columns, placeholders)

    validation = validate_mapped_rows(rows, placeholders, mapping, defaults or {})

    return {
        "filename": filename,
        "row_count": len(rows),
        "columns": columns,
        "suggested_mapping": mapping,
        "rows": rows,
        **validation,
    }


def validate_mapped_rows(
    rows: list[dict[str, Any]],
    placeholders: list[str],
    mapping: dict[str, str],
    defaults: dict[str, str],
) -> dict[str, Any]:
    """
    Build normalized candidate records using `mapping` + `defaults` fallback,
    and identify missing fields and duplicate records.
    """
    records: list[dict[str, str]] = []
    missing_issues: list[dict[str, Any]] = []
    duplicate_indices: list[int] = []
    seen_keys: dict[tuple[str, str], int] = {}

    for idx, row in enumerate(rows):
        rec: dict[str, str] = {}
        row_missing: list[str] = []
        for ph in placeholders:
            col = mapping.get(ph, "")
            val = str(row.get(col, "")).strip() if col else ""
            if not val:
                val = str(defaults.get(ph, "")).strip()
            if not val:
                row_missing.append(ph)
            rec[ph] = val
        records.append(rec)

        if row_missing:
            missing_issues.append({"row": idx + 1, "missing_fields": row_missing})

        # Duplicate check based on candidate_name + offer_reference (or first value)
        cname = rec.get("candidate_name", "").lower()
        oref = rec.get("offer_reference", "").lower()
        dedup_key = (cname, oref) if (cname or oref) else (str(sorted(rec.items())), "")
        if cname and dedup_key in seen_keys:
            duplicate_indices.append(idx + 1)
        elif cname:
            seen_keys[dedup_key] = idx + 1

    return {
        "mapped_records": records,
        "missing_issues": missing_issues,
        "duplicate_rows": duplicate_indices,
    }
