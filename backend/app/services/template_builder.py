"""
Builds the immutable HARVIK Internship Offer Letter master template DOCX
by combining:
  - Visual design, media, header, footer, watermark, stamp, signature, page setup
    from `NK INTERNSHIP.docx` (Master Design Template)
  - Complete 3-page textual content, structure, typography, and formatting
    from `NK INTERNSHIP.pdf` (Complete Content Reference)
  - Dynamic {{placeholder}} tokens for bulk personalization.
"""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
import lxml.etree as ET
from PIL import Image


class MissingBrandAssetError(FileNotFoundError):
    """Raised when any required official company brand asset is missing."""


REQUIRED_BRAND_ASSETS = {
    "top_logo": "top_logo.png",
    "watermark": "watermark.png",
    "signature": "signature.png",
    "stamp": "stamp.png",
}


def validate_and_load_brand_assets(assets_dir: str | Path) -> dict[str, tuple[bytes, tuple[int, int]]]:
    """
    Verify that all four fixed company brand assets exist in SmartDoc/assets/
    and return their raw PNG bytes and pixel dimensions. Never generates
    synthetic or AI replacements if any asset is missing.
    """
    assets_dir = Path(assets_dir)
    missing: list[str] = []
    loaded: dict[str, tuple[bytes, tuple[int, int]]] = {}

    for key, filename in REQUIRED_BRAND_ASSETS.items():
        asset_path = assets_dir / filename
        if not asset_path.is_file() or asset_path.stat().st_size == 0:
            missing.append(str(asset_path))
            continue
        raw = asset_path.read_bytes()
        try:
            with Image.open(io.BytesIO(raw)) as im:
                size = im.size
        except Exception as exc:
            raise MissingBrandAssetError(
                f"Company brand asset '{filename}' at {asset_path} is unreadable or corrupted: {exc}"
            ) from exc
        loaded[key] = (raw, size)

    if missing:
        raise MissingBrandAssetError(
            "Required official company brand assets are missing from SmartDoc/assets/: "
            + ", ".join(missing)
            + ". Please restore the original files instead of generating replacements."
        )

    return loaded

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC_NS = "http://schemas.openxmlformats.org/drawingml/2006/picture"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

W = f"{{{W_NS}}}"
R = f"{{{R_NS}}}"
WP = f"{{{WP_NS}}}"
A = f"{{{A_NS}}}"
PIC = f"{{{PIC_NS}}}"

PT_TO_EMU = 12700
PT_TO_TWIPS = 20

COLOR_NAVY = "1A3A5C"
COLOR_BLUE_RULE = "2462A6"
COLOR_TEXT = "333333"
COLOR_BLACK = "000000"
COLOR_MUTED = "555555"
COLOR_GRAY_RULE = "CCCCCC"


def _make_rpr(
    *,
    bold: bool = False,
    italic: bool = False,
    underline: bool = False,
    color: str = COLOR_TEXT,
    size_pt: float = 11.0,
    font: str = "Calibri",
) -> ET._Element:
    rpr = ET.Element(f"{W}rPr")
    rfonts = ET.SubElement(rpr, f"{W}rFonts")
    rfonts.set(f"{W}ascii", font)
    rfonts.set(f"{W}hAnsi", font)
    rfonts.set(f"{W}cs", font)
    rfonts.set(f"{W}eastAsia", font)
    if bold:
        ET.SubElement(rpr, f"{W}b")
    if italic:
        ET.SubElement(rpr, f"{W}i")
    if underline:
        u = ET.SubElement(rpr, f"{W}u")
        u.set(f"{W}val", "single")
        u.set(f"{W}color", color)
    c = ET.SubElement(rpr, f"{W}color")
    c.set(f"{W}val", color)
    sz_val = str(int(round(size_pt * 2)))
    sz = ET.SubElement(rpr, f"{W}sz")
    sz.set(f"{W}val", sz_val)
    sz_cs = ET.SubElement(rpr, f"{W}szCs")
    sz_cs.set(f"{W}val", sz_val)
    return rpr


def _add_run(
    p: ET._Element,
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    underline: bool = False,
    color: str = COLOR_TEXT,
    size_pt: float = 11.0,
    font: str = "Calibri",
) -> ET._Element:
    r = ET.SubElement(p, f"{W}r")
    r.append(
        _make_rpr(
            bold=bold,
            italic=italic,
            underline=underline,
            color=color,
            size_pt=size_pt,
            font=font,
        )
    )
    t = ET.SubElement(r, f"{W}t")
    if text.startswith(" ") or text.endswith(" ") or "  " in text:
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text
    return r


def _make_p(
    *,
    space_before_pt: float = 0,
    space_after_pt: float = 0,
    line_pt: float | None = None,
    left_pt: float = 14.4,
    right_pt: float = 14.4,
    hanging_pt: float = 0,
    align: str | None = None,
    bottom_border_color: str | None = None,
    bottom_border_sz: int = 4,
    bottom_border_space: int = 3,
    keep_next: bool = False,
    page_break_before: bool = False,
) -> ET._Element:
    """
    Note on margins:
    The master DOCX has pgMar left=720 twips (36 pt), right=720 twips (36 pt).
    Adding ind left=14.4 pt (288 twips) puts text at 36 + 14.4 = 50.4 pt,
    which matches NK INTERNSHIP.pdf's exact x=50.4 pt left margin and x=561.6 pt right edge!
    """
    p = ET.Element(f"{W}p")
    ppr = ET.SubElement(p, f"{W}pPr")
    if page_break_before:
        ET.SubElement(ppr, f"{W}pageBreakBefore")
    if keep_next:
        ET.SubElement(ppr, f"{W}keepNext")
    if bottom_border_color:
        pbdr = ET.SubElement(ppr, f"{W}pBdr")
        b = ET.SubElement(pbdr, f"{W}bottom")
        b.set(f"{W}val", "single")
        b.set(f"{W}sz", str(bottom_border_sz))
        b.set(f"{W}space", str(bottom_border_space))
        b.set(f"{W}color", bottom_border_color)

    sp = ET.SubElement(ppr, f"{W}spacing")
    sp.set(f"{W}before", str(int(round(space_before_pt * PT_TO_TWIPS))))
    sp.set(f"{W}after", str(int(round(space_after_pt * PT_TO_TWIPS))))
    if line_pt is not None:
        sp.set(f"{W}line", str(int(round(line_pt * PT_TO_TWIPS))))
        sp.set(f"{W}lineRule", "exact")
    else:
        # 13.4 pt exact line spacing matches NK INTERNSHIP.pdf body lines
        sp.set(f"{W}line", "268")
        sp.set(f"{W}lineRule", "exact")

    ind = ET.SubElement(ppr, f"{W}ind")
    ind.set(f"{W}left", str(int(round(left_pt * PT_TO_TWIPS))))
    ind.set(f"{W}right", str(int(round(right_pt * PT_TO_TWIPS))))
    if hanging_pt:
        ind.set(f"{W}hanging", str(int(round(hanging_pt * PT_TO_TWIPS))))

    if align:
        jc = ET.SubElement(ppr, f"{W}jc")
        jc.set(f"{W}val", align)
    return p


def _make_hr_paragraph(color: str = COLOR_GRAY_RULE, space_before_pt: float = 4, space_after_pt: float = 6) -> ET._Element:
    """Thin full-width horizontal rule matching the PDF's #CCCCCC dividers."""
    p = _make_p(
        space_before_pt=space_before_pt,
        space_after_pt=space_after_pt,
        line_pt=2.0,
        left_pt=13.0,
        right_pt=13.0,
        bottom_border_color=color,
        bottom_border_sz=4,
        bottom_border_space=1,
    )
    _add_run(p, "", size_pt=1.0)
    return p


def _make_section_heading(title: str, *, space_before_pt: float = 9.0, page_break_before: bool = False) -> ET._Element:
    p = _make_p(
        space_before_pt=space_before_pt,
        space_after_pt=3.6,
        line_pt=13.0,
        left_pt=14.4,
        right_pt=13.0,
        bottom_border_color=COLOR_BLUE_RULE,
        bottom_border_sz=4,
        bottom_border_space=2,
        keep_next=True,
        page_break_before=page_break_before,
    )
    _add_run(p, title, bold=True, color=COLOR_NAVY, size_pt=11.5)
    return p


def _make_bullet(text: str, *, space_after_pt: float = 2.5) -> ET._Element:
    """
    Matches PDF bullets:
    ● at x=68.4 pt (36 + 32.4 pt), text at x=86.4 pt (36 + 50.4 pt).
    So left_pt=50.4, hanging_pt=18.0!
    """
    p = _make_p(
        space_before_pt=0,
        space_after_pt=space_after_pt,
        left_pt=50.4,
        right_pt=14.4,
        hanging_pt=18.0,
    )
    # Add tab stop at 50.4pt relative to margin so bullet aligns cleanly
    ppr = p.find(f"{W}pPr")
    tabs = ET.SubElement(ppr, f"{W}tabs")
    tab = ET.SubElement(tabs, f"{W}tab")
    tab.set(f"{W}val", "left")
    tab.set(f"{W}pos", str(int(round(50.4 * PT_TO_TWIPS))))

    _add_run(p, "●", bold=False, color=COLOR_BLACK, size_pt=10.0, font="Times New Roman")
    r_tab = ET.SubElement(p, f"{W}r")
    r_tab.append(_make_rpr(color=COLOR_BLACK, size_pt=10.0, font="Arial"))
    ET.SubElement(r_tab, f"{W}tab")
    _add_run(p, text, bold=True, color=COLOR_NAVY, size_pt=11.0)
    return p


def _patch_header_with_blue_rule_and_watermark(
    header_xml_bytes: bytes,
    header_rels_bytes: bytes,
    top_blue_rule_el: ET._Element,
    watermark_anchor_el: ET._Element,
    logo_size: tuple[int, int],
    watermark_size: tuple[int, int],
) -> tuple[bytes, bytes]:
    """
    Ensure the top_logo.png, top blue rule (#2462A6 at y=96.5pt), and center
    HARVIK watermark.png (behindDoc=1 centered on page) appear consistently on
    every page via header1.xml with original aspect ratios preserved.
    """
    hdr_root = ET.fromstring(header_xml_bytes)
    hdr_rels = ET.fromstring(header_rels_bytes)

    # Point header logo relationship (rId1) to media/top_logo.png
    existing_ids = set()
    for rel in hdr_rels:
        rid = rel.attrib.get("Id")
        if rid:
            existing_ids.add(rid)
        if rid == "rId1":
            rel.set("Target", "media/top_logo.png")

    # Add watermark relationship pointing to media/watermark.png
    wm_rid = None
    for rel in hdr_rels:
        if rel.attrib.get("Target") == "media/watermark.png":
            wm_rid = rel.attrib.get("Id")
            break
    if not wm_rid:
        idx = 10
        while f"rId{idx}" in existing_ids:
            idx += 1
        wm_rid = f"rId{idx}"
        new_rel = ET.SubElement(hdr_rels, f"{{{REL_NS}}}Relationship")
        new_rel.set("Id", wm_rid)
        new_rel.set("Type", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image")
        new_rel.set("Target", "media/watermark.png")

    hdr_p = hdr_root.find(f"{W}p")

    # Preserve top_logo.png aspect ratio inside the original 180pt wide header slot
    logo_w_emu = int(round(180.0 * PT_TO_EMU))  # 2286000 EMU
    lw, lh = logo_size
    logo_h_emu = int(round(logo_w_emu * (lh / lw))) if lw else 542925
    for anchor in hdr_p.findall(f".//{WP}anchor"):
        doc_pr = anchor.find(f"{WP}docPr")
        if doc_pr is not None and doc_pr.attrib.get("name") == "Image 1":
            ext = anchor.find(f"{WP}extent")
            if ext is not None:
                ext.set("cx", str(logo_w_emu))
                ext.set("cy", str(logo_h_emu))
            for sp_ext in anchor.iter(f"{A}ext"):
                sp_ext.set("cx", str(logo_w_emu))
                sp_ext.set("cy", str(logo_h_emu))

    # 1. Top blue horizontal rule anchored to page at x=48.96pt (621791 EMU), y=96.5pt (1225550 EMU)
    rule_run = copy.deepcopy(top_blue_rule_el.find(f"{W}r"))
    for anchor in rule_run.iter(f"{WP}anchor"):
        anchor.set("behindDoc", "1")
        pos_v = anchor.find(f"{WP}positionV")
        if pos_v is not None:
            pos_v.set("relativeFrom", "page")
            off = pos_v.find(f"{WP}posOffset")
            if off is not None:
                off.text = str(int(round(96.5 * PT_TO_EMU)))
    # Update VML fallback top position if present
    for shape in rule_run.iter("{urn:schemas-microsoft-com:vml}shape"):
        style = shape.attrib.get("style", "")
        style = style.replace("margin-top:-18.4pt", "margin-top:96.5pt")
        style = style.replace("mso-position-vertical-relative:text", "mso-position-vertical-relative:page")
        shape.set("style", style)
    hdr_p.append(rule_run)

    # 2. Watermark anchored to page at exact PDF horizontal center & y=360.04pt, preserving aspect ratio
    wm_w_pt = 445.25  # 528.5 - 83.25 in NK INTERNSHIP.pdf
    ww, wh = watermark_size
    wm_h_pt = wm_w_pt * (wh / ww) if ww else 103.49
    wm_x_pt = (612.0 - wm_w_pt) / 2.0  # centered on 612pt letter width -> 83.375pt
    # Center vertically inside the reference watermark box (360.04..463.53 -> center 411.785)
    wm_y_pt = 411.785 - (wm_h_pt / 2.0)

    wm_run = copy.deepcopy(watermark_anchor_el.find(f"{W}r"))
    for anchor in wm_run.iter(f"{WP}anchor"):
        anchor.set("behindDoc", "1")
        pos_h = anchor.find(f"{WP}positionH")
        if pos_h is not None:
            pos_h.set("relativeFrom", "page")
            off_h = pos_h.find(f"{WP}posOffset")
            if off_h is not None:
                off_h.text = str(int(round(wm_x_pt * PT_TO_EMU)))
        pos_v = anchor.find(f"{WP}positionV")
        if pos_v is not None:
            pos_v.set("relativeFrom", "page")
            off_v = pos_v.find(f"{WP}posOffset")
            if off_v is not None:
                off_v.text = str(int(round(wm_y_pt * PT_TO_EMU)))
        ext = anchor.find(f"{WP}extent")
        if ext is not None:
            ext.set("cx", str(int(round(wm_w_pt * PT_TO_EMU))))
            ext.set("cy", str(int(round(wm_h_pt * PT_TO_EMU))))
    for sp_ext in wm_run.iter(f"{A}ext"):
        sp_ext.set("cx", str(int(round(wm_w_pt * PT_TO_EMU))))
        sp_ext.set("cy", str(int(round(wm_h_pt * PT_TO_EMU))))
    for blip in wm_run.iter(f"{A}blip"):
        blip.set(f"{R}embed", wm_rid)
    hdr_p.append(wm_run)

    return (
        ET.tostring(hdr_root, xml_declaration=True, encoding="UTF-8", standalone=True),
        ET.tostring(hdr_rels, xml_declaration=True, encoding="UTF-8", standalone=True),
    )


def build_harvik_master_template(
    source_docx_path: str | Path,
    output_docx_path: str | Path,
    assets_dir: str | Path | None = None,
) -> Path:
    """
    Create the HARVIK master template DOCX from the original `NK_INTERNSHIP.docx`
    and fixed official brand assets in `SmartDoc/assets/` without modifying the
    source files.
    """
    source_docx_path = Path(source_docx_path)
    output_docx_path = Path(output_docx_path)
    output_docx_path.parent.mkdir(parents=True, exist_ok=True)

    if assets_dir is None:
        # Default to SmartDoc/assets relative to workspace root
        assets_dir = source_docx_path.parent.parent / "assets"
    brand_assets = validate_and_load_brand_assets(assets_dir)

    with zipfile.ZipFile(source_docx_path, "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}

    # Embed the 4 official company brand assets from SmartDoc/assets/
    entries["word/media/top_logo.png"] = brand_assets["top_logo"][0]
    entries["word/media/watermark.png"] = brand_assets["watermark"][0]
    entries["word/media/image3.png"] = brand_assets["signature"][0]
    entries["word/media/image5.png"] = brand_assets["signature"][0]
    entries["word/media/image4.png"] = brand_assets["stamp"][0]
    entries["word/media/image6.png"] = brand_assets["stamp"][0]

    doc_root = ET.fromstring(entries["word/document.xml"])
    body = doc_root.find(f"{W}body")
    orig_elements = list(body)

    # Extract preserved visual design pieces from NK INTERNSHIP.docx:
    # orig_elements[3]: top blue rule Graphic 5
    # orig_elements[8]: watermark rId9
    # orig_elements[16]: signature + stamp + "For HarvikTechnologies Private Limited"
    # orig_elements[22]: "Lead AI Engineer"
    # orig_elements[23]: grey separator Graphic 31
    # orig_elements[25]: final sectPr (pgSz, pgMar)
    top_blue_rule_el = orig_elements[3]
    watermark_el = orig_elements[8]
    sig_stamp_el = copy.deepcopy(orig_elements[16])
    lead_ai_el = copy.deepcopy(orig_elements[22])
    # Clean up Lead AI Engineer spacing so it sits directly beneath the stamp/sig
    lead_ppr = lead_ai_el.find(f"{W}pPr")
    if lead_ppr is not None:
        sp = lead_ppr.find(f"{W}spacing")
        if sp is None:
            sp = ET.SubElement(lead_ppr, f"{W}spacing")
        sp.set(f"{W}before", "0")
        sp.set(f"{W}after", "40")

    # Adjust sig_stamp_el spacing so it anchors cleanly under "Sincerely,"
    sig_ppr = sig_stamp_el.find(f"{W}pPr")
    if sig_ppr is not None:
        sp = sig_ppr.find(f"{W}spacing")
        if sp is not None:
            sp.set(f"{W}before", "0")
            sp.set(f"{W}after", "0")

    # Patch header1.xml so logo, top blue rule & watermark render on all 3 pages identically
    new_hdr, new_hdr_rels = _patch_header_with_blue_rule_and_watermark(
        entries["word/header1.xml"],
        entries["word/_rels/header1.xml.rels"],
        top_blue_rule_el,
        watermark_el,
        brand_assets["top_logo"][1],
        brand_assets["watermark"][1],
    )
    entries["word/header1.xml"] = new_hdr
    entries["word/_rels/header1.xml.rels"] = new_hdr_rels

    # Build final sectPr referencing header1 (rId7) and footer1 (rId8) with original pgSz & pgMar
    final_sect = copy.deepcopy(orig_elements[25])
    pg_mar = final_sect.find(f"{W}pgMar")
    if pg_mar is not None:
        # 1995 twips = 99.75 pt top margin matching NK INTERNSHIP.pdf Page 3 heading (y=99.74pt)
        pg_mar.set(f"{W}top", "1995")
    # Ensure headerReference & footerReference are present in final sectPr
    if final_sect.find(f"{W}headerReference") is None:
        href = ET.Element(f"{W}headerReference")
        href.set(f"{W}type", "default")
        href.set(f"{R}id", "rId7")
        final_sect.insert(0, href)
    if final_sect.find(f"{W}footerReference") is None:
        fref = ET.Element(f"{W}footerReference")
        fref.set(f"{W}type", "default")
        fref.set(f"{R}id", "rId8")
        final_sect.insert(1, fref)

    # Clear body and assemble exact 3-page content from NK INTERNSHIP.pdf
    for child in list(body):
        body.remove(child)

    # ================= PAGE 1 – OFFER LETTER =================
    p = _make_p(space_before_pt=1.5, space_after_pt=4.0, align="right", left_pt=14.4, right_pt=14.4)
    _add_run(p, "Date: {{offer_date}}", bold=True, color=COLOR_NAVY, size_pt=11.0)
    body.append(p)

    p = _make_p(space_before_pt=0, space_after_pt=4.0, align="right", left_pt=14.4, right_pt=14.4)
    _add_run(p, "Place: {{place}}", bold=True, color=COLOR_NAVY, size_pt=11.0)
    body.append(p)

    p = _make_p(space_before_pt=0, space_after_pt=4.0, left_pt=14.4, right_pt=14.4)
    _add_run(p, "Offer Reference: {{offer_reference}}", bold=True, color=COLOR_BLACK, size_pt=9.5)
    body.append(p)

    p = _make_p(space_before_pt=0, space_after_pt=1.5, left_pt=14.4, right_pt=14.4)
    _add_run(p, "To,", bold=True, color=COLOR_BLACK, size_pt=11.0)
    body.append(p)

    p = _make_p(space_before_pt=0, space_after_pt=1.0, left_pt=14.4, right_pt=14.4)
    _add_run(p, "{{candidate_name}}", bold=True, color=COLOR_TEXT, size_pt=11.0)
    body.append(p)

    p = _make_p(space_before_pt=0, space_after_pt=4.0, left_pt=14.4, right_pt=14.4)
    _add_run(p, "{{candidate_address}}", bold=False, color=COLOR_TEXT, size_pt=11.0)
    body.append(p)

    p = _make_p(space_before_pt=0, space_after_pt=5.5, left_pt=14.4, right_pt=14.4)
    _add_run(p, "Subject: ", bold=True, color=COLOR_NAVY, size_pt=11.5)
    _add_run(p, "Internship Offer Letter", bold=True, underline=True, color=COLOR_NAVY, size_pt=11.5)
    body.append(p)

    # Thin grey separator under Subject (places "Dear ..." at y=259.37pt matching NK INTERNSHIP.pdf)
    body.append(_make_hr_paragraph(COLOR_GRAY_RULE, space_before_pt=11.0, space_after_pt=28.0))

    p = _make_p(space_before_pt=0.0, space_after_pt=5.0, left_pt=14.4, right_pt=14.4)
    _add_run(p, "Dear ", bold=False, color=COLOR_TEXT, size_pt=11.0)
    _add_run(p, "{{candidate_name}}", bold=True, color=COLOR_TEXT, size_pt=11.0)
    _add_run(p, ",", bold=False, color=COLOR_TEXT, size_pt=11.0)
    body.append(p)

    p = _make_p(space_before_pt=0, space_after_pt=5.5, left_pt=14.4, right_pt=11.0)
    _add_run(p, "We are pleased to offer you an internship with ", color=COLOR_TEXT, size_pt=11.0)
    _add_run(p, "HarvikTechnologies Private Limited", bold=True, color=COLOR_NAVY, size_pt=11.0)
    _add_run(p, " for the position of ", color=COLOR_TEXT, size_pt=11.0)
    _add_run(p, "{{internship_role}}", bold=True, color=COLOR_TEXT, size_pt=11.0)
    _add_run(
        p,
        ". This internship is designed to provide you with professional exposure, practical learning, "
        "and an opportunity to work in a dynamic corporate environment aligned with our mission to "
        "Innovate • Integrate • Elevate.",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    # Section 1: Internship Details
    body.append(_make_section_heading("1.  Internship Details", space_before_pt=10.5))
    body.append(_make_bullet("Start Date: {{internship_start_date}}", space_after_pt=2.0))
    body.append(_make_bullet("End Date: {{internship_end_date}}", space_after_pt=2.0))
    body.append(_make_bullet("Work Location: {{work_location}}", space_after_pt=2.0))
    body.append(_make_bullet("Working Hours: {{working_hours}}", space_after_pt=2.0))
    body.append(_make_bullet("Stipend: {{stipend}}", space_after_pt=4.5))

    p = _make_p(space_before_pt=0, space_after_pt=5.0, left_pt=14.4, right_pt=11.0)
    _add_run(
        p,
        "The internship shall be for a fixed duration as mentioned above unless terminated earlier in accordance with the terms of this letter.",
        italic=True,
        color=COLOR_MUTED,
        size_pt=11.0,
    )
    body.append(p)

    # Section 2: Nature of Engagement
    body.append(_make_section_heading("2.  Nature of Engagement", space_before_pt=10.5))
    p = _make_p(space_before_pt=0, space_after_pt=5.0, left_pt=14.4, right_pt=11.0)
    _add_run(
        p,
        "This internship is intended for training and learning purposes only. It does not constitute employment, and there is no employer-employee relationship between you and the Company. Participation in this internship does not guarantee future employment with HarvikTechnologies Private Limited.",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    # Section 3: Confidentiality
    body.append(_make_section_heading("3.  Confidentiality", space_before_pt=10.5))
    p = _make_p(space_before_pt=0, space_after_pt=4.0, left_pt=14.4, right_pt=11.0)
    _add_run(
        p,
        "During the course of your internship, you may have access to confidential and proprietary information, including but not limited to business operations, client data, internal processes, and trade practices. You agree to:",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    body.append(_make_bullet("Maintain strict confidentiality of all such information", space_after_pt=2.0))
    body.append(_make_bullet("Not disclose any information to third parties without prior written consent", space_after_pt=2.0))
    body.append(_make_bullet("Use such information solely for internship-related purposes", space_after_pt=2.0))
    body.append(
        _make_bullet(
            "Protect the personal data of the Company, its clients, and its employees, and handle such data strictly in accordance with applicable data protection laws",
            space_after_pt=4.0,
        )
    )

    p = _make_p(space_before_pt=0, space_after_pt=0, left_pt=14.4, right_pt=14.4)
    _add_run(
        p,
        "This obligation shall survive even after completion or termination of the internship.",
        italic=True,
        color=COLOR_MUTED,
        size_pt=11.0,
    )
    body.append(p)

    # ================= PAGE 2 – TERMS AND CONDITIONS =================
    # Small top spacer paragraph on Page 2 matches NK INTERNSHIP.pdf y=123.74pt
    p2_spacer = _make_p(space_before_pt=0, space_after_pt=0, line_pt=22.5, left_pt=14.4, right_pt=14.4, page_break_before=True, keep_next=True)
    _add_run(p2_spacer, "", size_pt=1.0)
    body.append(p2_spacer)

    body.append(_make_section_heading("4.  Code of Conduct", space_before_pt=0.0))
    p = _make_p(space_before_pt=0, space_after_pt=5.0, left_pt=14.4, right_pt=11.0)
    _add_run(
        p,
        "You are expected to maintain the highest standards of professionalism, integrity, and discipline during your internship. You shall adhere to all Company policies, procedures, and guidelines as applicable. Any misconduct, breach of policies, or inappropriate behaviour may result in immediate termination of the internship.",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    body.append(_make_section_heading("5.  Attendance and Leave", space_before_pt=11.5))
    p = _make_p(space_before_pt=0, space_after_pt=5.0, left_pt=14.4, right_pt=11.0)
    _add_run(
        p,
        "You are expected to adhere to prescribed working hours and maintain regular attendance. Leave of up to two (2) days per month may be availed, subject to prior approval. Any leave must be communicated and approved in advance by the concerned supervisor or authority. Excessive absenteeism or unapproved leave may result in termination of the internship.",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    body.append(_make_section_heading("6.  Intellectual Property", space_before_pt=11.5))
    p = _make_p(space_before_pt=0, space_after_pt=5.0, left_pt=14.4, right_pt=9.5)
    _add_run(
        p,
        "Any intellectual property, source code, documentation, designs, models, prompts, datasets, workflows, inventions, or other materials specifically created or developed by the Intern in connection with assigned internship work or using Company resources shall belong to HarvikTechnologies Private Limited, subject to applicable law. Pre-existing intellectual property owned by the Intern before joining the internship shall remain the property of the Intern.",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    body.append(_make_section_heading("7.  Stipend and Benefits", space_before_pt=11.5))
    p = _make_p(space_before_pt=0, space_after_pt=5.0, left_pt=14.4, right_pt=11.0)
    _add_run(
        p,
        "The stipend mentioned above shall be paid in accordance with the Company's payment cycle and policies. No additional benefits, allowances, or reimbursements shall be applicable unless explicitly stated in a separate written agreement.",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    body.append(_make_section_heading("8.  Termination", space_before_pt=11.5))
    p = _make_p(space_before_pt=0, space_after_pt=5.0, left_pt=14.4, right_pt=11.0)
    _add_run(
        p,
        "Either the Company or the Intern may terminate the internship by providing one week of prior written notice. In cases involving misconduct, breach of confidentiality, serious policy violations, or other material violations of the terms of this letter, the Company may terminate the internship with immediate effect, subject to applicable law.",
        color=COLOR_BLACK,
        size_pt=11.0,
    )
    body.append(p)

    body.append(_make_section_heading("9.  Certification", space_before_pt=11.5))
    p = _make_p(space_before_pt=0, space_after_pt=5.0, left_pt=14.4, right_pt=11.0)
    _add_run(
        p,
        "Upon successful completion of the internship, subject to satisfactory performance, attendance, completion of assigned activities, and compliance with Company policies, the Intern shall be eligible to receive an Internship Completion Certificate issued by HarvikTechnologies Private Limited.",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    body.append(_make_section_heading("10. Governing Law", space_before_pt=11.5))
    p = _make_p(space_before_pt=0, space_after_pt=5.0, left_pt=14.4, right_pt=11.0)
    _add_run(p, "This letter shall be governed by and construed in accordance with the ", color=COLOR_TEXT, size_pt=11.0)
    _add_run(p, "laws of India", bold=True, color=COLOR_TEXT, size_pt=11.0)
    _add_run(p, ". Any disputes arising shall be subject to the jurisdiction of courts located in ", color=COLOR_TEXT, size_pt=11.0)
    _add_run(p, "Hyderabad, Telangana", bold=True, color=COLOR_TEXT, size_pt=11.0)
    _add_run(p, ".", color=COLOR_TEXT, size_pt=11.0)
    body.append(p)

    body.append(_make_section_heading("11. Acceptance of Offer", space_before_pt=11.5))
    p = _make_p(space_before_pt=0, space_after_pt=0, left_pt=14.4, right_pt=11.0)
    _add_run(
        p,
        "Kindly sign and return a copy of this letter to the Human Resources Department within five (5) days as a token of your acceptance of the above terms and conditions. Your internship will commence upon receipt of your acceptance.",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    # ================= PAGE 3 – CLOSING AND ACKNOWLEDGEMENT =================
    body.append(_make_section_heading("12. Entire Agreement", space_before_pt=0.0, page_break_before=True))
    p = _make_p(space_before_pt=0, space_after_pt=10.0, left_pt=14.4, right_pt=11.0)
    _add_run(
        p,
        "This letter sets out the entire agreement between you and HarvikTechnologies Private Limited with respect to your internship and supersedes all prior discussions and understandings, whether written or oral. If any provision of this letter is held to be invalid or unenforceable, the remaining provisions shall continue in full force and effect.",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    # Thin grey divider after 12. Entire Agreement (y=177.74pt)
    body.append(_make_hr_paragraph(COLOR_GRAY_RULE, space_before_pt=4.0, space_after_pt=9.5))

    p = _make_p(space_before_pt=0, space_after_pt=7.5, left_pt=14.4, right_pt=11.0)
    _add_run(p, "We are excited to have you join ", color=COLOR_TEXT, size_pt=11.0)
    _add_run(p, "HarvikTechnologies Private Limited", bold=True, color=COLOR_NAVY, size_pt=11.0)
    _add_run(p, " and wish you a meaningful and enriching learning experience.", color=COLOR_TEXT, size_pt=11.0)
    body.append(p)

    p = _make_p(space_before_pt=1.5, space_after_pt=0.0, left_pt=14.4, right_pt=14.4, line_pt=13.4)
    _add_run(p, "Sincerely,", bold=True, color=COLOR_BLACK, size_pt=11.0)
    body.append(p)

    # Preserved original signature + stamp + "For HarvikTechnologies Private Limited"
    # Anchor vertically from paragraph top so "For HarvikTechnologies..." sits at y=235.7pt and Lead AI Engineer at y=302.8pt
    for anchor in sig_stamp_el.iter(f"{WP}anchor"):
        pos_v = anchor.find(f"{WP}positionV")
        if pos_v is not None and pos_v.attrib.get("relativeFrom") == "paragraph":
            off_v = pos_v.find(f"{WP}posOffset")
            if off_v is not None and off_v.text:
                # Shift Textbox 27 and Group 28 (stamp+signature) upward to match NK INTERNSHIP.pdf
                cur_emu = int(off_v.text)
                off_v.text = str(cur_emu - int(round(18.7 * PT_TO_EMU)))
    body.append(sig_stamp_el)
    for _ in range(5):
        spacer = _make_p(space_before_pt=0, space_after_pt=0, line_pt=11.5, left_pt=14.4, right_pt=14.4)
        _add_run(spacer, "", size_pt=11.0)
        body.append(spacer)
    body.append(lead_ai_el)

    # Thin grey divider before Acknowledgement and Acceptance (y=333.53pt)
    body.append(_make_hr_paragraph(COLOR_GRAY_RULE, space_before_pt=16.5, space_after_pt=8.0))

    p = _make_p(space_before_pt=0.0, space_after_pt=18.0, left_pt=14.4, right_pt=14.4)
    _add_run(p, "Acknowledgement and Acceptance", bold=True, color=COLOR_NAVY, size_pt=12.0)
    body.append(p)

    p = _make_p(space_before_pt=0, space_after_pt=18.0, left_pt=14.4, right_pt=11.0)
    _add_run(p, "I, ", color=COLOR_TEXT, size_pt=11.0)
    _add_run(p, "{{candidate_name}}", bold=True, color=COLOR_TEXT, size_pt=11.0)
    _add_run(
        p,
        ", have read, understood, and agree to the terms and conditions mentioned in this Internship Offer Letter.",
        color=COLOR_TEXT,
        size_pt=11.0,
    )
    body.append(p)

    p = _make_p(space_before_pt=4.0, space_after_pt=18.0, left_pt=14.9, right_pt=14.4)
    _add_run(p, "Signature: ____________________", bold=True, color=COLOR_TEXT, size_pt=11.0)
    body.append(p)

    p = _make_p(space_before_pt=4.0, space_after_pt=18.0, left_pt=14.9, right_pt=14.4)
    _add_run(p, "Name: {{candidate_name}}", bold=True, color=COLOR_TEXT, size_pt=11.0)
    body.append(p)

    p = _make_p(space_before_pt=4.0, space_after_pt=0.0, left_pt=14.9, right_pt=14.4)
    _add_run(p, "Date: ____________________", bold=True, color=COLOR_TEXT, size_pt=11.0)
    body.append(p)

    # Final section properties (page size, margins, header/footer refs)
    body.append(final_sect)

    entries["word/document.xml"] = ET.tostring(
        doc_root, xml_declaration=True, encoding="UTF-8", standalone=True
    )

    with zipfile.ZipFile(output_docx_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, content in entries.items():
            zout.writestr(name, content)

    return output_docx_path
