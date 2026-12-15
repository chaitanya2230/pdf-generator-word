"""
Pure-Python serverless DOCX-to-PDF fallback using PyMuPDF.
Used ONLY when neither LibreOffice headless nor Microsoft Word COM is installed
(for example, on Vercel Linux serverless functions).
On HARVIK Internship Offer Letters, preserves the exact letterhead, logo, header,
footer, blue/grey rules, centered watermark, mixed-run bold/italic/underline/color
formatting, paragraph justification, spacing, bullets, and signature+stamp assets.
"""
from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path
import lxml.etree as ET
import pymupdf

from ..config import ASSETS_DIR, HARVIK_REFERENCE_PDF
from .work_order_engine import (
    COLOR_BLACK,
    COLOR_BLUE_RULE,
    COLOR_GRAY_RULE,
    COLOR_NAVY,
    LEFT_X,
    RIGHT_X,
    RULE_LEFT,
    RULE_RIGHT,
    _load_fonts,
    _wrap_text,
)

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
W = f"{{{W_NS}}}"
MC = f"{{{MC_NS}}}"
TWIPS_TO_PT = 1.0 / 20.0


@dataclass
class _StyledWord:
    text: str
    bold: bool
    italic: bool
    underline: bool
    color: tuple[float, float, float]
    size: float
    is_space: bool = False


def _hex_to_rgb(hx: str) -> tuple[float, float, float]:
    hx = (hx or "").strip().lstrip("#")
    if len(hx) != 6:
        return COLOR_BLACK
    return (int(hx[0:2], 16) / 255.0, int(hx[2:4], 16) / 255.0, int(hx[4:6], 16) / 255.0)


def _make_harvik_internship_letterhead() -> pymupdf.Document:
    """
    Create a 1-page blank HARVIK letterhead from NK_INTERNSHIP.pdf by stripping
    only body text & vector underlines in y=98..720 while preserving the header,
    top logo, blue header/footer rules, centered watermark, and footer text.
    """
    doc = pymupdf.open(str(HARVIK_REFERENCE_PDF))
    doc.select([0])
    page = doc[0]
    page.add_redact_annot(pymupdf.Rect(40, 99, 575, 720), fill=False)
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_NONE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
    )
    return doc


def _extract_docx_paragraphs(docx_path: Path) -> tuple[dict, list[dict]]:
    """Read page margins and paragraphs with full spacing, borders, runs, and drawings."""
    with zipfile.ZipFile(docx_path, "r") as z:
        root = ET.fromstring(z.read("word/document.xml"))
    body = root.find(f"{W}body")

    pg_mar = {"top": 99.75, "left": 36.0, "right": 36.0, "bottom": 61.0}
    sect = body.find(f"{W}sectPr")
    if sect is not None:
        pm = sect.find(f"{W}pgMar")
        if pm is not None:
            for k in ("top", "left", "right", "bottom"):
                v = pm.attrib.get(f"{W}{k}")
                if v:
                    pg_mar[k] = int(v) * TWIPS_TO_PT

    items: list[dict] = []
    for el in body:
        if el.tag != f"{W}p":
            continue
        ppr = el.find(f"{W}pPr")
        align = "left"
        bottom_color = None
        page_break = False
        is_bullet = False
        space_before = 0.0
        space_after = 0.0
        line_pt = 13.44
        left_ind = 14.4
        right_ind = 14.4
        hanging_ind = 0.0

        if ppr is not None:
            if ppr.find(f"{W}pageBreakBefore") is not None:
                page_break = True
            jc = ppr.find(f"{W}jc")
            if jc is not None:
                align = jc.attrib.get(f"{W}val", "left")
            pbdr = ppr.find(f"{W}pBdr")
            if pbdr is not None and pbdr.find(f"{W}bottom") is not None:
                bottom_color = pbdr.find(f"{W}bottom").attrib.get(f"{W}color")
            sp = ppr.find(f"{W}spacing")
            if sp is not None:
                if sp.attrib.get(f"{W}before"):
                    space_before = int(sp.attrib[f"{W}before"]) * TWIPS_TO_PT
                if sp.attrib.get(f"{W}after"):
                    space_after = int(sp.attrib[f"{W}after"]) * TWIPS_TO_PT
                if sp.attrib.get(f"{W}line"):
                    line_pt = max(1.0, int(sp.attrib[f"{W}line"]) * TWIPS_TO_PT)
            ind = ppr.find(f"{W}ind")
            if ind is not None:
                if ind.attrib.get(f"{W}left"):
                    left_ind = int(ind.attrib[f"{W}left"]) * TWIPS_TO_PT
                if ind.attrib.get(f"{W}right"):
                    right_ind = int(ind.attrib[f"{W}right"]) * TWIPS_TO_PT
                if ind.attrib.get(f"{W}hanging"):
                    hanging_ind = int(ind.attrib[f"{W}hanging"]) * TWIPS_TO_PT
                    if hanging_ind > 0:
                        is_bullet = True

        runs = []
        has_drawing = False
        for ch in el:
            if ch.tag != f"{W}r":
                continue
            if ch.find(f".//{MC}AlternateContent") is not None:
                has_drawing = True
                continue
            if ch.find(f"{W}tab") is not None and not "".join(t.text or "" for t in ch.findall(f"{W}t")):
                continue
            rpr = ch.find(f"{W}rPr")
            bold = rpr is not None and rpr.find(f"{W}b") is not None
            italic = rpr is not None and rpr.find(f"{W}i") is not None
            underline = rpr is not None and rpr.find(f"{W}u") is not None
            color_hex = "333333"
            size_pt = 11.04
            if rpr is not None:
                c = rpr.find(f"{W}color")
                if c is not None and c.attrib.get(f"{W}val"):
                    color_hex = c.attrib[f"{W}val"]
                sz = rpr.find(f"{W}sz")
                if sz is not None and sz.attrib.get(f"{W}val"):
                    val_pt = int(sz.attrib[f"{W}val"]) / 2.0
                    # Match PDF export rounding (11 -> 11.04, 11.5 -> 11.52)
                    size_pt = 11.04 if val_pt == 11.0 else 11.52 if val_pt == 11.5 else val_pt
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
                "space_before": space_before,
                "space_after": space_after,
                "line_pt": line_pt,
                "left_ind": left_ind,
                "right_ind": right_ind,
                "hanging_ind": hanging_ind,
                "runs": runs,
                "full_text": "".join(r["text"] for r in runs),
            }
        )
    return pg_mar, items


def _font_for_style(fonts, bold: bool, italic: bool):
    if bold:
        return fonts.bold_name, fonts.bold_font
    if italic:
        return fonts.italic_name, fonts.italic_font
    return fonts.reg_name, fonts.reg_font


def _tokenize_runs(runs: list[dict]) -> list[_StyledWord]:
    """Break mixed-style runs into word and space tokens preserving inline styles."""
    tokens: list[_StyledWord] = []
    for r in runs:
        col = _hex_to_rgb(r["color"])
        sz = float(r["size"])
        txt = r["text"]
        i = 0
        while i < len(txt):
            if txt[i].isspace():
                j = i
                while j < len(txt) and txt[j].isspace():
                    j += 1
                tokens.append(_StyledWord(" ", r["bold"], r["italic"], r["underline"], col, sz, is_space=True))
                i = j
            else:
                j = i
                while j < len(txt) and not txt[j].isspace():
                    j += 1
                tokens.append(_StyledWord(txt[i:j], r["bold"], r["italic"], r["underline"], col, sz, is_space=False))
                i = j
    return tokens


def _wrap_styled_tokens(tokens: list[_StyledWord], fonts, max_width: float) -> list[list[_StyledWord]]:
    """Wrap styled word/space tokens cleanly without breaking mixed-style runs."""
    # Group consecutive non-space tokens (e.g., "NEMMADI", "KISHORE" + ",") as atomic units
    chunks: list[list[_StyledWord]] = []
    cur_word: list[_StyledWord] = []
    for tok in tokens:
        if tok.is_space:
            if cur_word:
                chunks.append(cur_word)
                cur_word = []
            chunks.append([tok])
        else:
            cur_word.append(tok)
    if cur_word:
        chunks.append(cur_word)

    def chunk_width(ch: list[_StyledWord]) -> float:
        w = 0.0
        for t in ch:
            _, fobj = _font_for_style(fonts, t.bold, t.italic)
            w += fobj.text_length(t.text, fontsize=t.size)
        return w

    lines: list[list[_StyledWord]] = []
    cur_line: list[_StyledWord] = []
    cur_w = 0.0

    for ch in chunks:
        is_sp = len(ch) == 1 and ch[0].is_space
        cw = chunk_width(ch)
        if not cur_line and is_sp:
            continue
        if cur_w + cw <= max_width * 1.008 or not cur_line:
            cur_line.extend(ch)
            cur_w += cw
        else:
            while cur_line and cur_line[-1].is_space:
                cur_line.pop()
            if cur_line:
                lines.append(cur_line)
            if is_sp:
                cur_line = []
                cur_w = 0.0
            else:
                cur_line = list(ch)
                cur_w = cw

    while cur_line and cur_line[-1].is_space:
        cur_line.pop()
    if cur_line:
        lines.append(cur_line)
    return lines


def _draw_styled_line(
    page: pymupdf.Page,
    fonts,
    line_tokens: list[_StyledWord],
    x_start: float,
    baseline_y: float,
    max_width: float,
    *,
    justify: bool = False,
) -> None:
    """Render one wrapped line preserving bold, italic, underline, color, and justification."""
    total_w = 0.0
    space_count = 0
    for t in line_tokens:
        _, fobj = _font_for_style(fonts, t.bold, t.italic)
        total_w += fobj.text_length(t.text, fontsize=t.size)
        if t.is_space:
            space_count += 1

    extra_per_space = 0.0
    if justify and space_count > 0 and total_w < max_width:
        gap = max_width - total_w
        if gap <= max_width * 0.35:
            extra_per_space = gap / space_count

    cx = x_start
    for t in line_tokens:
        fname, fobj = _font_for_style(fonts, t.bold, t.italic)
        tw = fobj.text_length(t.text, fontsize=t.size)
        if t.is_space:
            if t.underline:
                page.draw_rect(
                    pymupdf.Rect(cx, baseline_y + 1.1, cx + tw + extra_per_space, baseline_y + 1.8),
                    color=None,
                    fill=t.color,
                )
            cx += tw + extra_per_space
            continue

        page.insert_text((cx, baseline_y), t.text, fontsize=t.size, fontname=fname, color=t.color)
        if t.underline:
            page.draw_rect(
                pymupdf.Rect(cx, baseline_y + 1.1, cx + tw, baseline_y + 1.8),
                color=None,
                fill=t.color,
            )
        cx += tw


def convert_docx_to_pdf_serverless(docx_path: Path, pdf_path: Path) -> Path:
    """
    Pure-Python PyMuPDF DOCX->PDF converter for serverless environments.
    Detects HARVIK Internship Offer Letters and renders them with full branding
    and exact run-by-run formatting matching NK INTERNSHIP.pdf.
    """
    pg_mar, paras = _extract_docx_paragraphs(docx_path)
    full_blob = "\n".join(p["full_text"] for p in paras)
    is_harvik = "HarvikTechnologies Private Limited" in full_blob and HARVIK_REFERENCE_PDF.is_file()

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    out_doc = pymupdf.open()

    if is_harvik:
        lh = _make_harvik_internship_letterhead()
        out_doc.insert_pdf(lh)
        page = out_doc[0]
        fonts = _load_fonts(page)
        margin_l = pg_mar["left"]
        margin_r = pg_mar["right"]
        top_start_y = max(99.5, pg_mar["top"]) + 3.0
        y = top_start_y

        def next_page() -> pymupdf.Page:
            out_doc.insert_pdf(lh)
            p = out_doc[-1]
            _load_fonts(p)
            return p

        sig_spacer_skip = 0
        prev_after = 0.0

        def advance_gap(cur_before: float, has_prev_border: bool = False) -> float:
            nonlocal prev_after
            if has_prev_border:
                gap = prev_after + cur_before
            else:
                gap = max(prev_after, cur_before)
            prev_after = 0.0
            return gap

        for p in paras:
            if p["page_break"]:
                page = next_page()
                y = top_start_y
                prev_after = 0.0

            # Handle signature/stamp drawing paragraph
            if p["has_drawing"]:
                if y + 95.0 > 715.0:
                    page = next_page()
                    y = top_start_y
                    prev_after = 0.0
                y += advance_gap(p["space_before"])
                stamp_p = ASSETS_DIR / "stamp.png"
                sig_p = ASSETS_DIR / "signature.png"
                if stamp_p.is_file():
                    page.insert_image(
                        pymupdf.Rect(395.97, y - 21.87, 487.20, y + 66.31),
                        filename=str(stamp_p),
                        keep_proportion=True,
                    )
                label = "For HarvikTechnologies Private Limited"
                lw = fonts.bold_font.text_length(label, fontsize=11.04)
                page.insert_text((RIGHT_X - lw, y + 8.84), label, fontsize=11.04, fontname=fonts.bold_name, color=COLOR_NAVY)
                if sig_p.is_file():
                    page.insert_image(
                        pymupdf.Rect(390.06, y + 25.20, 560.22, y + 53.20),
                        filename=str(sig_p),
                        keep_proportion=True,
                    )
                # Advance past stamp height (~67.1pt below "For Harvik..." baseline -> y=302.8)
                y += 67.1
                prev_after = p["space_after"]
                sig_spacer_skip = 4
                continue

            txt = p["full_text"].strip()

            # Skip the 4 empty spacer paragraphs following sig_stamp_el in DOCX
            if not txt and sig_spacer_skip > 0:
                sig_spacer_skip -= 1
                continue

            # Pure horizontal rule paragraph
            if not txt and p["bottom_color"]:
                y += advance_gap(p["space_before"])
                rule_col = COLOR_BLUE_RULE if p["bottom_color"] == "2462A6" else COLOR_GRAY_RULE
                rule_x0 = margin_l + p["left_ind"]
                rule_x1 = 612.0 - margin_r - p["right_ind"]
                page.draw_rect(pymupdf.Rect(rule_x0, y, rule_x1, y + 0.48), color=None, fill=rule_col)
                y += p["line_pt"]
                prev_after = p["space_after"]
                continue

            # Empty spacer paragraph (e.g., Page 2 top offset)
            if not txt:
                y += advance_gap(p["space_before"]) + p["line_pt"]
                prev_after = p["space_after"]
                continue

            # "Lead AI Engineer" right-aligned below signature/stamp
            if txt == "Lead AI Engineer":
                sig_spacer_skip = 0
                y += advance_gap(p["space_before"])
                page.insert_text((430.51, y + 8.84), txt, fontsize=11.04, fontname=fonts.reg_name, color=COLOR_BLACK)
                y += p["line_pt"]
                prev_after = p["space_after"]
                continue

            y += advance_gap(p["space_before"])

            # Right-aligned lines (Date:, Place:)
            if p["align"] == "right":
                tokens = _tokenize_runs(p["runs"])
                line_w = sum(_font_for_style(fonts, t.bold, t.italic)[1].text_length(t.text, fontsize=t.size) for t in tokens)
                rx = 612.0 - margin_r - p["right_ind"]
                _draw_styled_line(page, fonts, tokens, rx - line_w, y + 8.84, line_w, justify=False)
                y += p["line_pt"]
                prev_after = p["space_after"]
                continue

            # Bulleted list items (● at x=68.4, text at x=86.4)
            if p["is_bullet"]:
                bullet_x = 68.42
                text_x = margin_l + p["left_ind"]
                max_w = (612.0 - margin_r - p["right_ind"]) - text_x
                # Strip leading bullet run character from XML runs
                clean_runs = []
                stripped_bullet = False
                for r in p["runs"]:
                    rt = r["text"]
                    if not stripped_bullet and "●" in rt:
                        rt = rt.replace("●", "", 1).lstrip()
                        stripped_bullet = True
                    if rt:
                        clean_runs.append({**r, "text": rt})
                tokens = _tokenize_runs(clean_runs)
                lines = _wrap_styled_tokens(tokens, fonts, max_w)
                if y + len(lines) * p["line_pt"] > 718.0:
                    page = next_page()
                    y = top_start_y
                    prev_after = 0.0
                page.insert_text((bullet_x, y + 8.84), "●", fontsize=9.96, fontname=fonts.reg_name, color=COLOR_BLACK)
                for ltok in lines:
                    _draw_styled_line(page, fonts, ltok, text_x, y + 8.84, max_w, justify=False)
                    y += p["line_pt"]
                prev_after = p["space_after"]
                continue

            # Normal, mixed-run, or section heading paragraphs
            x0 = margin_l + p["left_ind"]
            max_w = (612.0 - margin_r - p["right_ind"]) - x0
            tokens = _tokenize_runs(p["runs"])
            lines = _wrap_styled_tokens(tokens, fonts, max_w)
            is_justify = p["align"] == "both"
            first_sz = float(p["runs"][0]["size"]) if p["runs"] else 11.04
            ascender = first_sz * 0.80

            if y + len(lines) * p["line_pt"] > 718.0:
                page = next_page()
                y = top_start_y
                prev_after = 0.0

            for idx_l, ltok in enumerate(lines):
                is_last = idx_l == len(lines) - 1
                _draw_styled_line(
                    page,
                    fonts,
                    ltok,
                    x0,
                    y + ascender,
                    max_w,
                    justify=is_justify and not is_last,
                )
                y += p["line_pt"]

            if p["bottom_color"]:
                rule_col = COLOR_BLUE_RULE if p["bottom_color"] == "2462A6" else COLOR_GRAY_RULE
                rule_x0 = RULE_LEFT
                rule_x1 = RULE_RIGHT
                page.draw_rect(pymupdf.Rect(rule_x0, y + 0.6, rule_x1, y + 1.08), color=None, fill=rule_col)
                y += 2.4
                prev_after = p["space_after"]
            else:
                prev_after = p["space_after"]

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
