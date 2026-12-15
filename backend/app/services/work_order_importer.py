"""
Excel/CSV bulk parser for Work Orders.
Supports:
  1. Grouped rows sharing the same `Reference Number` (multiple work items per Work Order).
  2. Single-row Work Orders with either one `(Work Description, Amount)` or
     semicolon-separated / JSON `Items` (e.g. `Deliverable 1 | 100000; Deliverable 2 | 150000`).
"""
from __future__ import annotations

import io
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any
import pandas as pd

from ..config import WO_DEFAULT_DATA
from .work_order_engine import format_indian_inr, indian_amount_in_words


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s).strip().lower()).strip("_")


def _get_col(row: dict[str, str], col_map: dict[str, str], aliases: list[str], default: str = "") -> str:
    for a in aliases:
        if a in col_map:
            val = str(row.get(col_map[a], "")).strip()
            if val:
                return val
    return default


def _parse_items_field(desc_val: str, amt_val: str) -> list[dict[str, str]]:
    desc_val = (desc_val or "").strip()
    amt_val = (amt_val or "").strip()
    if desc_val.startswith("["):
        try:
            arr = json.loads(desc_val)
            if isinstance(arr, list):
                out = []
                for idx, it in enumerate(arr):
                    out.append(
                        {
                            "sno": str(it.get("sno") or f"{idx + 1:02d}"),
                            "description": str(it.get("description") or it.get("work_description") or ""),
                            "amount": str(it.get("amount") or "0"),
                        }
                    )
                if out:
                    return out
        except Exception:
            pass

    if ";" in desc_val and "|" in desc_val:
        out = []
        for idx, part in enumerate(desc_val.split(";")):
            part = part.strip()
            if not part:
                continue
            pieces = [p.strip() for p in part.split("|")]
            d = pieces[0]
            a = pieces[1] if len(pieces) > 1 else (amt_val or "0")
            out.append({"sno": f"{idx + 1:02d}", "description": d, "amount": a})
        if out:
            return out

    return [{"sno": "01", "description": desc_val, "amount": amt_val or "0"}]


def parse_work_order_spreadsheet(content: bytes, filename: str) -> dict[str, Any]:
    ext = Path(filename).suffix.lower()
    buf = io.BytesIO(content)
    if ext == ".csv":
        df = pd.read_csv(buf, dtype=str, keep_default_na=False)
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(buf, dtype=str, keep_default_na=False, engine="openpyxl" if ext == ".xlsx" else None)
    else:
        raise ValueError(f"Unsupported spreadsheet format '{ext}'. Please upload .csv or .xlsx.")

    df.columns = [str(c).strip() for c in df.columns]
    df = df.apply(lambda col: col.map(lambda v: str(v).strip() if v is not None else ""))
    df = df[df.apply(lambda r: any(bool(v) for v in r), axis=1)].reset_index(drop=True)

    col_map = {_norm(c): c for c in df.columns}
    rows = df.to_dict(orient="records")

    grouped: dict[str, dict[str, Any]] = {}
    order_keys: list[str] = []
    missing_issues: list[dict[str, Any]] = []

    for r_idx, row in enumerate(rows):
        ref = _get_col(row, col_map, ["reference_number", "ref", "ref_no", "wo_ref", "work_order_ref"])
        org = _get_col(row, col_map, ["organization_name", "organization", "to", "institution", "client", "recipient"])
        group_key = ref or f"__row_{r_idx + 1}_{org}"

        desc_raw = _get_col(row, col_map, ["work_description", "description", "deliverable", "items"])
        amt_raw = _get_col(row, col_map, ["amount", "amount_inr", "inr", "cost", "price"], "0")
        row_items = _parse_items_field(desc_raw, amt_raw)

        attn_name = _get_col(row, col_map, ["attn_name", "person_1_name", "attn", "contact_name"])
        attn_desig = _get_col(row, col_map, ["attn_designation", "person_1_designation", "designation"])
        attn_dept = _get_col(row, col_map, ["attn_department", "person_1_department", "department"])
        attn_campus = _get_col(row, col_map, ["attn_campus", "person_1_campus", "institution_campus", "campus"])
        attn_role = _get_col(row, col_map, ["attn_role", "person_1_role", "role"])

        if group_key not in grouped:
            missing_fields: list[str] = []
            if not ref:
                missing_fields.append("reference_number")
            if not org:
                missing_fields.append("organization_name")
            if not desc_raw:
                missing_fields.append("work_description")
            if missing_fields:
                missing_issues.append({"row": r_idx + 1, "missing_fields": missing_fields})

            contacts: list[dict[str, str]] = []
            if attn_name:
                contacts.append(
                    {
                        "name": attn_name,
                        "designation": attn_desig,
                        "department": attn_dept,
                        "institution_campus": attn_campus,
                        "role": attn_role,
                    }
                )
            # Optional second contact columns in flat CSV
            attn2_name = _get_col(row, col_map, ["person_2_name", "attn_2_name"])
            if attn2_name:
                contacts.append(
                    {
                        "name": attn2_name,
                        "designation": _get_col(row, col_map, ["person_2_designation", "attn_2_designation"]),
                        "department": _get_col(row, col_map, ["person_2_department", "attn_2_department"]),
                        "institution_campus": _get_col(row, col_map, ["person_2_campus", "attn_2_campus"]),
                        "role": _get_col(row, col_map, ["person_2_role", "attn_2_role"]),
                    }
                )

            wo_rec = {
                "date": _get_col(row, col_map, ["date", "wo_date", "order_date"], WO_DEFAULT_DATA["date"]),
                "place": _get_col(row, col_map, ["place", "city"], WO_DEFAULT_DATA["place"]),
                "reference_number": ref or f"2026/HARVIK/WO/{r_idx + 1:02d}",
                "organization_name": org,
                "recipient_address": _get_col(row, col_map, ["recipient_address", "address", "org_address"]).replace("\\n", "\n"),
                "attn_contacts": contacts,
                "subject": _get_col(row, col_map, ["subject", "work_order_subject", "sub"]),
                "greeting": _get_col(row, col_map, ["greeting"], "Dear Sir"),
                "intro_paragraph": _get_col(row, col_map, ["intro_paragraph", "intro"], WO_DEFAULT_DATA["intro_paragraph"]),
                "project_title": _get_col(row, col_map, ["project_title", "title"]),
                "project_description": _get_col(row, col_map, ["project_description", "project_details"]),
                "items": list(row_items),
                "terms_conditions": list(WO_DEFAULT_DATA["terms_conditions"]),
            }
            if not wo_rec["subject"] and wo_rec["project_title"]:
                wo_rec["subject"] = f"Issue of Work Order for {wo_rec['project_title']}"
            grouped[group_key] = wo_rec
            order_keys.append(group_key)
        else:
            existing = grouped[group_key]
            # Append extra item(s) & any new attn contact from this grouped row
            for it in row_items:
                if it["description"]:
                    existing["items"].append(
                        {
                            "sno": f"{len(existing['items']) + 1:02d}",
                            "description": it["description"],
                            "amount": it["amount"],
                        }
                    )
            if attn_name and all(c["name"] != attn_name for c in existing["attn_contacts"]):
                existing["attn_contacts"].append(
                    {
                        "name": attn_name,
                        "designation": attn_desig,
                        "department": attn_dept,
                        "institution_campus": attn_campus,
                        "role": attn_role,
                    }
                )

    work_orders: list[dict[str, Any]] = []
    for k in order_keys:
        rec = grouped[k]
        total = Decimal("0")
        for idx, it in enumerate(rec["items"]):
            it["sno"] = f"{idx + 1:02d}"
            cleaned = str(it.get("amount") or "0").replace(",", "").replace("₹", "").strip()
            try:
                total += Decimal(cleaned or "0")
            except Exception:
                pass
        rec["total_amount"] = float(total)
        rec["total_formatted"] = format_indian_inr(total)
        rec["amount_in_words"] = indian_amount_in_words(total)
        work_orders.append(rec)

    return {
        "filename": filename,
        "raw_row_count": len(rows),
        "work_order_count": len(work_orders),
        "columns": list(df.columns),
        "work_orders": work_orders,
        "missing_issues": missing_issues,
    }
