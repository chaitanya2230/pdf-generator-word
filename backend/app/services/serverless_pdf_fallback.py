"""
Pure-Python serverless DOCX-to-PDF fallback using PyMuPDF + python-docx.
Used ONLY when neither LibreOffice headless nor Microsoft Word COM is installed
(for example, on Vercel Linux serverless functions).
On HARVIK Internship Offer Letters, preserves the exact letterhead, logo, header,
footer, blue/grey rules, centered watermark, and signature+stamp assets.
"""
from __future__ import annotations

import zipfile
from pathlib import Path
import lxml.etree as ET
import pymupdf

from ..config import ASSETS_DIR, HARVIK_REFERENCE_PDF
from .work_order_engine import (
    COLOR_BLACK,
    COLOR_BLUE_RULE,
    COLOR_GRAY_RULE,
    COLOR_MUTED,
    COLOR_NAVY,
    LEFT_X,
    RIGHT_X,
    RULE_LEFT,
    RULE_RIGHT,
    _load_fonts,
    _wrap_text,
)

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{W_NS}}}"


def _make_harvik_internship_letterhead() -> pymupdf.Document:
    """
    Create a 1-page blank HARVIK letterhead from NK_INTERNSHIP.pdf by stripping
    only body text & vector underlines in y=98..720 while preserving the header,
    top logo, blue header/footer rules, centered watermark, and footer text.
    """
    doc = pymupdf.open(str(HARVIK_REFERENCE_PDF))
    # Keep only page 1 and strip body area preserving watermark image!
    doc.select([0])
    page = doc[0]
    page.add_redact_annot(pymupdf.Rect(40, 99, 575, 720), fill=False)
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_NONE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
    )
    return doc


def _extract_docx_paragraphs(docx_path: Path) -> list[dict]:
    """Read paragraphs, runs (bold/italic/underline/color), borders, alignment, and page breaks."""
    with zipfile.ZipFile(docx_path, "r") as z:
        root = ET.fromstring(z.read("word/document.xml"))
    body = root.find(f"{W}body")
    items: list[dict] = []
    for el in body:
        if el.tag != f"{W}p":
            continue
        ppr = el.find(f"{W}pPr")
        align = "left"
        bottom_color = None
        page_break = False
        is_bullet = False
        if ppr is not None:
            if ppr.find(f"{W}pageBreakBefore") is not None:
                page_break = True
            jc = ppr.find(f"{W}jc")
            if jc is not None:
                align = jc.attrib.get(f"{W}val", "left")
            pbdr = ppr.find(f"{W}pBdr")
            if pbdr is not None and pbdr.find(f"{W}bottom") is not None:
                bottom_color = pbdr.find(f"{W}bottom").attrib.get(f"{W}color")
            ind = ppr.find(f"{W}ind")
            if ind is not None and int(ind.attrib.get(f"{W}hanging", "0")) > 0:
                is_bullet = True

        runs = []
        has_drawing = False
        for ch in el:
            if ch.tag != f"{W}r":
                continue
            if ch.find(".//{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent") is not None:
                has_drawing = True
                continue
            rpr = ch.find(f"{W}rPr")
            bold = rpr is not None and rpr.find(f"{W}b") is not None
            italic = rpr is not None and rpr.find(f"{W}i") is not None
            underline = rpr is not None and rpr.find(f"{W}u") is not None
            color_hex = "333333"
            size_pt = 11.0
            if rpr is not None:
                c = rpr.find(f"{W}color")
                if c is not None and c.attrib.get(f"{W}val"):
                    color_hex = c.attrib[f"{W}val"]
                sz = rpr.find(f"{W}sz")
                if sz is not None and sz.attrib.get(f"{W}val"):
                    size_pt = int(sz.attrib[f"{W}val"]) / 2.0
            text = "".join(t.text or "" for t in ch.findall(f"{W}t"))
            if text:
                runs.append(
                    {
                        "text": text,
                        "bold": bold,
                        "italic": italic,
                        "underline": underline,
                        "color": color_hex,
                        "size": size_pt,
                    }
                )
        items.append(
            {
                "align": align,
                "bottom_color": bottom_color,
                "page_break": page_break,
                "is_bullet": is_bullet,
                "has_drawing": has_drawing,
                "runs": runs,
                "full_text": "".join(r["text"] for r in runs),
            }
        )
    return items


def _hex_to_rgb(hx: str) -> tuple[float, float, float]:
    hx = hx.strip().lstrip("#")
    if len(hx) != 6:
        return COLOR_BLACK
    return (int(hx[0:2], 16) / 255.0, int(hx[2:4], 16) / 255.0, int(hx[4:6], 16) / 255.0)


def convert_docx_to_pdf_serverless(docx_path: Path, pdf_path: Path) -> Path:
    """
    Pure-Python PyMuPDF DOCX->PDF converter for serverless environments.
    Detects HARVIK Internship Offer Letters and renders them with full branding.
    """
    paras = _extract_docx_paragraphs(docx_path)
    full_blob = "\n".join(p["full_text"] for p in paras)
    is_harvik = "HarvikTechnologies Private Limited" in full_blob and HARVIK_REFERENCE_PDF.is_file()

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    out_doc = pymupdf.open()

    if is_harvik:
        lh = _make_harvik_internship_letterhead()
        out_doc.insert_pdf(lh)
        page = out_doc[0]
        fonts = _load_fonts(page)
        y = 107.0

        def next_page() -> pymupdf.Page:
            out_doc.insert_pdf(lh)
            p = out_doc[-1]
            _load_fonts(p)
            return p

        sig_rendered = False
        for p in paras:
            if p["page_break"]:
                page = next_page()
                y = 107.0

            # Handle signature/stamp drawing paragraph
            if p["has_drawing"]:
                if y + 100 > 715:
                    page = next_page()
                    y = 107.0
                label = "For HarvikTechnologies Private Limited"
                lw = fonts.bold_font.text_length(label, fontsize=11.0)
                page.insert_text((RIGHT_X - lw, y + 18.0), label, fontsize=11.0, fontname=fonts.bold_name, color=COLOR_NAVY)
                stamp_p = ASSETS_DIR / "stamp.png"
                sig_p = ASSETS_DIR / "signature.png"
                if stamp_p.is_file():
                    page.insert_image(pymupdf.Rect(395.9, y + 2.0, 487.2, y + 90.0), filename=str(stamp_p), keep_proportion=True)
                if sig_p.is_file():
                    page.insert_image(pymupdf.Rect(390.0, y + 48.0, 560.2, y + 76.0), filename=str(sig_p), keep_proportion=True)
                y += 98.0
                sig_rendered = True
                continue

            txt = p["full_text"].strip()
            # Pure horizontal rule paragraph
            if not txt and p["bottom_color"]:
                rule_col = COLOR_BLUE_RULE if p["bottom_color"] == "2462A6" else COLOR_GRAY_RULE
                page.draw_rect(pymupdf.Rect(RULE_LEFT, y, RULE_RIGHT, y + 0.5), color=None, fill=rule_col)
                y += 10.0
                continue

            if not txt:
                if sig_rendered:
                    continue
                y += 4.0
                continue

            if txt == "Lead AI Engineer":
                sig_rendered = False
                page.insert_text((430.0, y), txt, fontsize=11.0, fontname=fonts.reg_name, color=COLOR_BLACK)
                y += 14.0
                continue

            # Determine style
            first_run = p["runs"][0] if p["runs"] else {"bold": False, "italic": False, "color": "333333", "size": 11.0}
            sz = min(11.5, float(first_run.get("size", 11.0)))
            color_rgb = _hex_to_rgb(first_run.get("color", "333333"))
            font_name = (
                fonts.bold_name if first_run.get("bold")
                else fonts.italic_name if first_run.get("italic")
                else fonts.reg_name
            )
            font_obj = (
                fonts.bold_font if first_run.get("bold")
                else fonts.italic_font if first_run.get("italic")
                else fonts.reg_font
            )

            if p["align"] == "right":
                w = font_obj.text_length(txt, fontsize=sz)
                page.insert_text((RIGHT_X - w, y), txt, fontsize=sz, fontname=font_name, color=color_rgb)
                y += 16.0
                continue

            if p["is_bullet"]:
                clean_txt = txt.lstrip("●").strip()
                lines = _wrap_text(clean_txt, fonts.bold_font, 10.8, RIGHT_X - 86.4)
                if y + len(lines) * 13.5 > 715:
                    page = next_page()
                    y = 104.0
                page.insert_text((68.4, y), "•", fontsize=11.0, fontname=fonts.bold_name, color=COLOR_BLACK)
                for l in lines:
                    page.insert_text((86.4, y), l, fontsize=10.8, fontname=fonts.bold_name, color=COLOR_NAVY)
                    y += 13.5
                y += 1.5
                continue

            # Regular or section heading paragraph
            lines = _wrap_text(txt, font_obj, sz, RIGHT_X - LEFT_X)
            if y + len(lines) * 13.4 > 715:
                page = next_page()
                y = 104.0
            for l in lines:
                page.insert_text((LEFT_X, y), l, fontsize=sz, fontname=font_name, color=color_rgb)
                y += 13.4

            if p["bottom_color"]:
                rule_col = COLOR_BLUE_RULE if p["bottom_color"] == "2462A6" else COLOR_GRAY_RULE
                y -= 8.0
                page.draw_rect(pymupdf.Rect(RULE_LEFT, y, RULE_RIGHT, y + 0.5), color=None, fill=rule_col)
                y += 12.0
            else:
                y += 4.5

        out_doc.save(str(pdf_path), garbage=3, deflate=True)
        out_doc.close()
        lh.close()
        return pdf_path

    # Generic DOCX fallback rendering
    page = out_doc.new_page(width=612, height=792)
    fonts = _load_fonts(page)
    y = 56.0
    for p in paras:
        if p["page_break"]:
            page = out_doc.new_page(width=612, height=792)
            _load_fonts(page)
            y = 56.0
        txt = p["full_text"].strip()
        if not txt:
            y += 8.0
            continue
        lines = _wrap_text(txt, fonts.reg_font, 11.0, 512.0)
        if y + len(lines) * 14.0 > 740:
            page = out_doc.new_page(width=612, height=792)
            _load_fonts(page)
            y = 56.0
        for l in lines:
            page.insert_text((50.0, y), l, fontsize=11.0, fontname=fonts.reg_name, color=COLOR_BLACK)
            y += 14.0
        y += 4.0

    out_doc.save(str(pdf_path), garbage=3, deflate=True)
    out_doc.close()
    return pdf_path
