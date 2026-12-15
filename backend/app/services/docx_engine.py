"""
Formatting-preserving DOCX inspection and placeholder replacement engine.
Handles placeholders in body paragraphs, tables, headers, footers, and
DrawingML/VML textboxes, even when a single {{placeholder}} is split across
multiple XML <w:r> runs by Microsoft Word.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
import lxml.etree as ET

from .template_builder import validate_and_load_brand_assets

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{W_NS}}}"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}")


def _paragraph_runs(p: ET._Element) -> list[ET._Element]:
    """Direct or hyperlink-wrapped <w:r> elements inside a paragraph (not nested textboxes)."""
    runs: list[ET._Element] = []
    for child in p:
        if child.tag == f"{W}r":
            # Skip runs that contain drawings/picts so we never corrupt embedded shapes
            if child.find(f"{W}drawing") is not None or child.find(f"{W}pict") is not None:
                continue
            if child.find(".//{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent") is not None:
                continue
            runs.append(child)
        elif child.tag == f"{W}hyperlink":
            for sub in child:
                if sub.tag == f"{W}r":
                    runs.append(sub)
    return runs


def _run_text(r: ET._Element) -> str:
    return "".join(t.text or "" for t in r.findall(f"{W}t"))


def _set_run_text(r: ET._Element, text: str) -> None:
    t_elems = r.findall(f"{W}t")
    if not t_elems:
        t = ET.SubElement(r, f"{W}t")
        t_elems = [t]
    t_elems[0].text = text
    if text.startswith(" ") or text.endswith(" ") or "  " in text:
        t_elems[0].set(XML_SPACE, "preserve")
    elif XML_SPACE in t_elems[0].attrib:
        del t_elems[0].attrib[XML_SPACE]
    for extra in t_elems[1:]:
        r.remove(extra)


def _replace_in_paragraph(p: ET._Element, replacements: dict[str, str]) -> int:
    """
    Replace all {{key}} occurrences in paragraph `p` while preserving each
    placeholder's starting run formatting (<w:rPr>). Returns replacement count.
    """
    runs = _paragraph_runs(p)
    if not runs:
        return 0

    run_texts = [_run_text(r) for r in runs]
    full_text = "".join(run_texts)
    if "{{" not in full_text:
        return 0

    matches = list(PLACEHOLDER_RE.finditer(full_text))
    if not matches:
        return 0

    # Map every character index in full_text to (run_idx, offset_in_run)
    char_map: list[tuple[int, int]] = []
    for r_idx, rt in enumerate(run_texts):
        for c_idx in range(len(rt)):
            char_map.append((r_idx, c_idx))

    replaced_count = 0
    # Process matches from end to start so earlier indices remain valid
    mutable_texts = list(run_texts)
    for m in reversed(matches):
        key = m.group(1)
        if key not in replacements:
            continue
        val = "" if replacements[key] is None else str(replacements[key])
        start, end = m.start(), m.end()
        start_run, start_off = char_map[start]
        end_run, end_off = char_map[end - 1]

        if start_run == end_run:
            t = mutable_texts[start_run]
            mutable_texts[start_run] = t[:start_off] + val + t[end_off + 1 :]
        else:
            # Put full replacement into the starting run (preserving its exact rPr)
            # and trim the middle/ending runs
            prefix = mutable_texts[start_run][:start_off]
            suffix = mutable_texts[end_run][end_off + 1 :]
            mutable_texts[start_run] = prefix + val
            for mid in range(start_run + 1, end_run):
                mutable_texts[mid] = ""
            mutable_texts[end_run] = suffix
        replaced_count += 1

    if replaced_count > 0:
        for r, new_t in zip(runs, mutable_texts):
            _set_run_text(r, new_t)

    return replaced_count


def _target_xml_names(namelist: list[str]) -> list[str]:
    return [
        n
        for n in namelist
        if n == "word/document.xml"
        or (n.startswith("word/header") and n.endswith(".xml"))
        or (n.startswith("word/footer") and n.endswith(".xml"))
    ]


def inspect_docx_template(docx_path: str | Path) -> dict:
    """
    Inspect a DOCX template without modifying it:
    returns placeholders, paragraph previews, page dimensions, media count, etc.
    """
    docx_path = Path(docx_path)
    placeholders: list[str] = []
    seen: set[str] = set()
    paragraphs: list[str] = []
    has_header = False
    has_footer = False
    media_files: list[str] = []

    with zipfile.ZipFile(docx_path, "r") as z:
        names = z.namelist()
        media_files = [n for n in names if n.startswith("word/media/")]
        has_header = any(n.startswith("word/header") for n in names)
        has_footer = any(n.startswith("word/footer") for n in names)

        for xml_name in _target_xml_names(names):
            root = ET.fromstring(z.read(xml_name))
            for p in root.iter(f"{W}p"):
                runs = _paragraph_runs(p)
                text = "".join(_run_text(r) for r in runs)
                if text.strip() and xml_name == "word/document.xml":
                    paragraphs.append(text.strip())
                for m in PLACEHOLDER_RE.finditer(text):
                    key = m.group(1)
                    if key not in seen:
                        seen.add(key)
                        placeholders.append(key)

    return {
        "placeholders": placeholders,
        "paragraph_count": len(paragraphs),
        "sample_paragraphs": paragraphs[:20],
        "has_header": has_header,
        "has_footer": has_footer,
        "media_count": len(media_files),
        "media_files": media_files,
    }


def render_docx_from_template(
    template_docx_path: str | Path,
    output_docx_path: str | Path,
    values: dict[str, str],
    *,
    is_harvik_master: bool = False,
    assets_dir: str | Path | None = None,
) -> tuple[Path, int]:
    """
    Create a fresh copy of `template_docx_path` at `output_docx_path` and
    replace all {{placeholder}} occurrences while preserving formatting,
    headers, footers, watermarks, stamps, signatures, and layout.

    When `is_harvik_master` is True, validates and loads the four permanent
    official company brand assets from SmartDoc/assets/ (raising
    MissingBrandAssetError if any is missing).
    """
    template_docx_path = Path(template_docx_path)
    output_docx_path = Path(output_docx_path)
    output_docx_path.parent.mkdir(parents=True, exist_ok=True)

    brand_overrides: dict[str, bytes] = {}
    if is_harvik_master and assets_dir is not None:
        loaded = validate_and_load_brand_assets(assets_dir)
        brand_overrides = {
            "word/media/top_logo.png": loaded["top_logo"][0],
            "word/media/watermark.png": loaded["watermark"][0],
            "word/media/image3.png": loaded["signature"][0],
            "word/media/image5.png": loaded["signature"][0],
            "word/media/image4.png": loaded["stamp"][0],
            "word/media/image6.png": loaded["stamp"][0],
        }

    # Normalize keys (strip outer whitespace)
    norm_values = {k.strip(): ("" if v is None else str(v)) for k, v in values.items()}

    total_replacements = 0
    with zipfile.ZipFile(template_docx_path, "r") as zin:
        names = zin.namelist()
        targets = set(_target_xml_names(names))
        with zipfile.ZipFile(output_docx_path, "w", zipfile.ZIP_DEFLATED) as zout:
            for name in names:
                data = brand_overrides.get(name) or zin.read(name)
                if name in targets:
                    root = ET.fromstring(data)
                    changed = 0
                    for p in root.iter(f"{W}p"):
                        changed += _replace_in_paragraph(p, norm_values)
                    if changed > 0:
                        total_replacements += changed
                        data = ET.tostring(
                            root, xml_declaration=True, encoding="UTF-8", standalone=True
                        )
                zout.writestr(name, data)

    return output_docx_path, total_replacements
