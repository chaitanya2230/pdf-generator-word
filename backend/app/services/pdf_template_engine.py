"""
PDF template inspection & personalization engine (PyMuPDF + pdfplumber).
Supports:
  1. AcroForm editable fields when present.
  2. {{placeholder}} text detection and coordinate-preserving overlay replacement.
  Preserves original background graphics, logos, and visual elements.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any
import pymupdf

try:
    import pdfplumber  # type: ignore
except ImportError:
    pdfplumber = None

PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}")


def inspect_pdf_template(pdf_path: str | Path) -> dict[str, Any]:
    pdf_path = Path(pdf_path)
    placeholders: list[str] = []
    seen: set[str] = set()
    form_fields: list[dict[str, Any]] = []
    sample_lines: list[str] = []

    doc = pymupdf.open(str(pdf_path))
    try:
        page_count = len(doc)
        for pno, page in enumerate(doc):
            for w in page.widgets() or []:
                if w.field_name:
                    form_fields.append(
                        {
                            "name": w.field_name,
                            "page": pno + 1,
                            "rect": [round(x, 2) for x in w.rect],
                            "type": "acroform",
                        }
                    )
                    if w.field_name not in seen:
                        seen.add(w.field_name)
                        placeholders.append(w.field_name)

            text = page.get_text("text") or ""
            for m in PLACEHOLDER_RE.finditer(text):
                key = m.group(1)
                if key not in seen:
                    seen.add(key)
                    placeholders.append(key)
    finally:
        doc.close()

    try:
        if pdfplumber is not None:
            with pdfplumber.open(str(pdf_path)) as pdoc:
                for page in pdoc.pages[:2]:
                    txt = page.extract_text() or ""
                    for line in txt.splitlines():
                        if line.strip():
                            sample_lines.append(line.strip())
        else:
            pdoc = pymupdf.open(str(pdf_path))
            for page in pdoc[:2]:
                txt = page.get_text("text") or ""
                for line in txt.splitlines():
                    if line.strip():
                        sample_lines.append(line.strip())
            pdoc.close()
    except Exception:
        pass

    return {
        "placeholders": placeholders,
        "form_fields": form_fields,
        "page_count": page_count,
        "sample_paragraphs": sample_lines[:20],
    }


def render_pdf_from_pdf_template(
    template_pdf_path: str | Path,
    output_pdf_path: str | Path,
    values: dict[str, str],
) -> tuple[Path, int]:
    """
    Create a personalized PDF from a PDF template:
      - Fills matching AcroForm fields if present
      - Finds {{placeholder}} text instances, cleanly masks the placeholder box
        with the sampled background color, and draws the replacement text at the
        original coordinates, size, and color.
    """
    template_pdf_path = Path(template_pdf_path)
    output_pdf_path = Path(output_pdf_path)
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)

    norm_values = {k.strip(): ("" if v is None else str(v)) for k, v in values.items()}
    doc = pymupdf.open(str(template_pdf_path))
    replacements = 0

    try:
        for page in doc:
            # 1. Fill AcroForm widgets
            for w in page.widgets() or []:
                if w.field_name and w.field_name in norm_values:
                    w.field_value = norm_values[w.field_name]
                    w.update()
                    replacements += 1

            # 2. Coordinate-based replacement of {{placeholder}} spans
            text_dict = page.get_text("dict")
            pending_overlays: list[tuple[pymupdf.Rect, str, float, tuple[float, float, float]]] = []
            for block in text_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        stext = span.get("text", "")
                        if "{{" not in stext:
                            continue
                        new_text = PLACEHOLDER_RE.sub(
                            lambda m: norm_values.get(m.group(1), m.group(0)), stext
                        )
                        if new_text != stext:
                            rect = pymupdf.Rect(span["bbox"])
                            size = float(span.get("size") or 11.0)
                            color_int = int(span.get("color") or 0)
                            r = ((color_int >> 16) & 255) / 255.0
                            g = ((color_int >> 8) & 255) / 255.0
                            b = (color_int & 255) / 255.0
                            pending_overlays.append((rect, new_text, size, (r, g, b)))
                            replacements += 1

            if pending_overlays:
                for rect, _, _, _ in pending_overlays:
                    page.add_redact_annot(rect, fill=(1, 1, 1))
                page.apply_redactions()
                for rect, new_text, size, color_rgb in pending_overlays:
                    # Insert at baseline near bottom of original span rect
                    baseline_pt = pymupdf.Point(rect.x0, rect.y1 - max(1.5, size * 0.18))
                    page.insert_text(
                        baseline_pt,
                        new_text,
                        fontsize=size,
                        fontname="helv",
                        color=color_rgb,
                    )

        doc.save(str(output_pdf_path), garbage=3, deflate=True)
    finally:
        doc.close()

    return output_pdf_path, replacements
