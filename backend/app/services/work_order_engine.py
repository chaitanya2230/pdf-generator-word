"""
HARVIKTECHNOLOGIES Work Order PDF Generation Engine.
Uses `SmartDoc/work_order/templates/Harvik_WO_02.pdf` and fixed brand assets in
`SmartDoc/work_order/assets/` as the immutable visual master, preserving header,
logo, WORK ORDER banner, blue lines, centered watermark, footer, fixed Terms &
Conditions, and original signature + company stamp.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any
import pymupdf


class MissingWorkOrderAssetError(FileNotFoundError):
    """Raised when the master Work Order PDF or any required brand asset is missing."""


REQUIRED_WO_ASSETS = {
    "top_logo": "wo_top_logo.png",
    "watermark": "wo_watermark.png",
    "signature": "wo_signature.png",
    "stamp": "wo_stamp.png",
}

COLOR_NAVY = (0.102, 0.227, 0.361)       # #1A3A5C
COLOR_BLUE_RULE = (0.145, 0.388, 0.651)  # #2462A6
COLOR_TOTAL_BG = (0.918, 0.945, 0.973)   # #EAF1F8
COLOR_GRAY_RULE = (0.8, 0.8, 0.8)        # #CCCCCC
COLOR_MUTED = (0.333, 0.333, 0.333)      # #555555
COLOR_BLACK = (0.0, 0.0, 0.0)
COLOR_WHITE = (1.0, 1.0, 1.0)

PAGE_W = 612.0
PAGE_H = 792.0
LEFT_X = 50.4
RIGHT_X = 561.7
RULE_LEFT = 48.96
RULE_RIGHT = 563.14
BODY_MAX_Y = 712.0  # safely above footer rule at y=726.22

# Table geometry matching Harvik_WO_02.pdf
COL_SNO_X0 = 50.64
COL_SNO_X1 = 95.66
COL_DESC_X0 = 95.66
COL_DESC_X1 = 441.91
COL_AMT_X0 = 441.91
COL_AMT_X1 = 561.94

DEFAULT_TERMS = [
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
# Backwards-compatible alias for health checks
FIXED_TERMS = [(t["label"], t["text"]) for t in DEFAULT_TERMS]


def format_indian_inr(amount: float | int | Decimal | str) -> str:
    """Format a numeric amount using Indian numbering (e.g., 250000 -> 2,50,000)."""
    if isinstance(amount, str):
        cleaned = amount.replace(",", "").replace("₹", "").strip()
        val = Decimal(cleaned or "0")
    else:
        val = Decimal(str(amount))

    val = val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    neg = val < 0
    val = abs(val)
    whole = int(val)
    frac = val - whole

    s = str(whole)
    if len(s) <= 3:
        formatted = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted = ",".join(reversed(groups)) + "," + last3

    if frac > 0:
        frac_str = f"{frac:.2f}"[1:]  # .XX
        formatted += frac_str
    return ("-" if neg else "") + formatted


_ONES = [
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
    "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
    "Seventeen", "Eighteen", "Nineteen",
]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two_digits(n: int) -> str:
    if n < 20:
        return _ONES[n]
    return (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")).strip()


def _three_digits(n: int) -> str:
    if n < 100:
        return _two_digits(n)
    rem = n % 100
    return (_ONES[n // 100] + " Hundred" + (" " + _two_digits(rem) if rem else "")).strip()


def _int_to_indian_words(n: int) -> str:
    if n == 0:
        return "Zero"
    parts: list[str] = []
    crore = n // 10_000_000
    n %= 10_000_000
    lakh = n // 100_000
    n %= 100_000
    thousand = n // 1_000
    n %= 1_000

    if crore:
        parts.append(f"{_int_to_indian_words(crore)} Crore")
    if lakh:
        parts.append(f"{_two_digits(lakh)} Lakh")
    if thousand:
        parts.append(f"{_two_digits(thousand)} Thousand")
    if n:
        parts.append(_three_digits(n))
    return " ".join(parts).strip()


def indian_amount_in_words(amount: float | int | Decimal | str) -> str:
    """Convert INR amount into Indian numbering words (Rupees ... Only)."""
    if isinstance(amount, str):
        cleaned = amount.replace(",", "").replace("₹", "").strip()
        val = Decimal(cleaned or "0")
    else:
        val = Decimal(str(amount))
    val = abs(val).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    rupees = int(val)
    paise = int(((val - rupees) * 100).to_integral_value())

    words = f"Rupees {_int_to_indian_words(rupees)}"
    if paise > 0:
        words += f" and {_two_digits(paise)} Paise"
    return f"{words} Only"


def validate_work_order_assets(master_pdf: Path, assets_dir: Path) -> dict[str, Path]:
    if not master_pdf.is_file() or master_pdf.stat().st_size == 0:
        raise MissingWorkOrderAssetError(f"Master Work Order PDF not found at {master_pdf}")
    paths: dict[str, Path] = {}
    missing: list[str] = []
    for key, fname in REQUIRED_WO_ASSETS.items():
        p = assets_dir / fname
        if not p.is_file() or p.stat().st_size == 0:
            missing.append(str(p))
        else:
            paths[key] = p
    if missing:
        raise MissingWorkOrderAssetError(
            "Required Work Order brand assets are missing: " + ", ".join(missing)
        )
    return paths


@dataclass
class _FontPack:
    reg_name: str
    bold_name: str
    italic_name: str
    reg_font: pymupdf.Font
    bold_font: pymupdf.Font
    italic_font: pymupdf.Font


def _load_fonts(page: pymupdf.Page) -> _FontPack:
    win_fonts = Path(r"C:\Windows\Fonts")
    reg_path = win_fonts / "calibri.ttf"
    bold_path = win_fonts / "calibrib.ttf"
    ital_path = win_fonts / "calibrii.ttf"

    if reg_path.is_file() and bold_path.is_file() and ital_path.is_file():
        page.insert_font(fontname="CalibriReg", fontfile=str(reg_path))
        page.insert_font(fontname="CalibriBold", fontfile=str(bold_path))
        page.insert_font(fontname="CalibriItal", fontfile=str(ital_path))
        return _FontPack(
            reg_name="CalibriReg",
            bold_name="CalibriBold",
            italic_name="CalibriItal",
            reg_font=pymupdf.Font(fontfile=str(reg_path)),
            bold_font=pymupdf.Font(fontfile=str(bold_path)),
            italic_font=pymupdf.Font(fontfile=str(ital_path)),
        )

    # Bundled Carlito (100% Calibri metric-compatible, SIL OFL) for Linux / Vercel serverless
    bundled_dir = Path(__file__).resolve().parent.parent / "fonts"
    ca_reg = bundled_dir / "Carlito-Regular.ttf"
    ca_bold = bundled_dir / "Carlito-Bold.ttf"
    ca_ital = bundled_dir / "Carlito-Italic.ttf"
    if ca_reg.is_file() and ca_bold.is_file() and ca_ital.is_file():
        page.insert_font(fontname="CarlitoReg", fontfile=str(ca_reg))
        page.insert_font(fontname="CarlitoBold", fontfile=str(ca_bold))
        page.insert_font(fontname="CarlitoItal", fontfile=str(ca_ital))
        return _FontPack(
            reg_name="CarlitoReg",
            bold_name="CarlitoBold",
            italic_name="CarlitoItal",
            reg_font=pymupdf.Font(fontfile=str(ca_reg)),
            bold_font=pymupdf.Font(fontfile=str(ca_bold)),
            italic_font=pymupdf.Font(fontfile=str(ca_ital)),
        )

    # Secondary DejaVuSans fallback
    dv_reg = bundled_dir / "DejaVuSans.ttf"
    dv_bold = bundled_dir / "DejaVuSans-Bold.ttf"
    dv_ital = bundled_dir / "DejaVuSans-Oblique.ttf"
    if dv_reg.is_file() and dv_bold.is_file() and dv_ital.is_file():
        page.insert_font(fontname="SansReg", fontfile=str(dv_reg))
        page.insert_font(fontname="SansBold", fontfile=str(dv_bold))
        page.insert_font(fontname="SansItal", fontfile=str(dv_ital))
        return _FontPack(
            reg_name="SansReg",
            bold_name="SansBold",
            italic_name="SansItal",
            reg_font=pymupdf.Font(fontfile=str(dv_reg)),
            bold_font=pymupdf.Font(fontfile=str(dv_bold)),
            italic_font=pymupdf.Font(fontfile=str(dv_ital)),
        )

    return _FontPack(
        reg_name="helv",
        bold_name="hebo",
        italic_name="heit",
        reg_font=pymupdf.Font("helv"),
        bold_font=pymupdf.Font("hebo"),
        italic_font=pymupdf.Font("heit"),
    )


def _wrap_text(text: str, font: pymupdf.Font, size: float, max_width: float) -> list[str]:
    lines: list[str] = []
    for raw_para in (text or "").splitlines() or [""]:
        words = raw_para.split()
        if not words:
            lines.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            cand = f"{cur} {w}"
            if font.text_length(cand, fontsize=size) <= max_width:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def _make_clean_letterhead_doc(master_pdf: Path) -> pymupdf.Document:
    """
    Create a 1-page blank letterhead from Harvik_WO_02.pdf by removing ONLY
    body text/drawings (y=132..720) and the bottom signature/stamp images (y=625..720),
    leaving the original header, logo, WORK ORDER heading, blue lines, centered
    HARVIK watermark, and footer completely intact.
    """
    doc = pymupdf.open(str(master_pdf))
    page = doc[0]
    # Remove body text and vector table/lines in y=131..624 while preserving watermark image!
    page.add_redact_annot(pymupdf.Rect(40, 131, 575, 624), fill=False)
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_NONE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
    )
    # Remove signature/stamp area (y=624..720) including old signature & stamp images
    page.add_redact_annot(pymupdf.Rect(40, 624, 575, 720), fill=False)
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_REMOVE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
    )
    return doc


def _format_attn_lines(attn_contacts: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for c in attn_contacts:
        name = str(c.get("name") or "").strip()
        desig = str(c.get("designation") or "").strip()
        dept = str(c.get("department") or "").strip()
        campus = str(c.get("institution_campus") or c.get("campus") or "").strip()
        role = str(c.get("role") or "").strip()
        if not any([name, desig, dept, campus, role]):
            continue
        line1_parts = [p for p in [name, desig, dept] if p]
        line1 = ", ".join(line1_parts)
        if campus or role:
            line1 += ","
        line2 = ""
        if campus and role:
            line2 = f"{campus} – {role}"
        elif campus:
            line2 = campus
        elif role:
            line2 = role
        if line1:
            lines.append(line1)
        if line2:
            lines.append(line2)
    return lines


def _compute_total_and_rows(items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], Decimal]:
    normalized: list[dict[str, Any]] = []
    total = Decimal("0")
    for idx, item in enumerate(items):
        sno = str(item.get("sno") or f"{idx + 1:02d}.").strip()
        if sno and not sno.endswith("."):
            sno += "."
        desc = str(item.get("description") or item.get("work_description") or "").strip()
        raw_amt = str(item.get("amount") or "0").replace(",", "").replace("₹", "").strip()
        amt_dec = Decimal(raw_amt or "0").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total += amt_dec
        normalized.append(
            {
                "sno": sno,
                "description": desc,
                "amount": amt_dec,
                "amount_formatted": format_indian_inr(amt_dec),
            }
        )
    return normalized, total


def render_work_order_pdf(
    data: dict[str, Any],
    output_pdf_path: str | Path,
    *,
    master_pdf: Path,
    assets_dir: Path,
) -> dict[str, Any]:
    """
    Generate a personalized Work Order PDF preserving Harvik_WO_02.pdf branding,
    watermark, footer, fixed Terms & Conditions, and signature + stamp.
    Automatically expands table & flows cleanly to extra pages if needed.
    """
    asset_paths = validate_work_order_assets(master_pdf, assets_dir)
    output_pdf_path = Path(output_pdf_path)
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)

    letterhead_src = _make_clean_letterhead_doc(master_pdf)
    out_doc = pymupdf.open()
    out_doc.insert_pdf(letterhead_src)
    page = out_doc[0]
    fonts = _load_fonts(page)

    def new_continuation_page() -> pymupdf.Page:
        out_doc.insert_pdf(letterhead_src)
        p = out_doc[-1]
        _load_fonts(p)
        return p

    # Extract fields
    wo_date = str(data.get("date") or "").strip()
    place = str(data.get("place") or "").strip()
    ref_no = str(data.get("reference_number") or "").strip()
    org_name = str(data.get("organization_name") or "").strip()
    recipient_addr = str(data.get("recipient_address") or "").strip()
    attn_contacts = data.get("attn_contacts") or []
    subject = str(data.get("subject") or "").strip()
    greeting = str(data.get("greeting") or "Dear Sir,").strip()
    if greeting and not greeting.endswith(","):
        greeting += ","
    intro_para = str(data.get("intro_paragraph") or "").strip()
    project_title = str(data.get("project_title") or "").strip()
    project_desc = str(data.get("project_description") or "").strip()
    items, total_amt = _compute_total_and_rows(data.get("items") or [])
    total_formatted = format_indian_inr(total_amt)
    amount_words = indian_amount_in_words(total_amt)

    SZ = 11.04
    LINE_H = 13.48

    # 1. Date & Place (right-aligned, matching Harvik_WO_02.pdf exact baselines)
    y = 145.94
    if wo_date:
        txt = f"Date: {wo_date}"
        w = fonts.bold_font.text_length(txt, fontsize=SZ)
        page.insert_text((RIGHT_X - w, y), txt, fontsize=SZ, fontname=fonts.bold_name, color=COLOR_NAVY)
    y += 17.4
    if place:
        txt = f"Place: {place}"
        w = fonts.bold_font.text_length(txt, fontsize=SZ)
        page.insert_text((RIGHT_X - w, y), txt, fontsize=SZ, fontname=fonts.bold_name, color=COLOR_NAVY)

    # 2. Ref & Recipient block
    y = 180.74
    page.insert_text((LEFT_X, y), f"Ref: {ref_no}", fontsize=SZ, fontname=fonts.bold_name, color=COLOR_BLACK)
    y += 17.4
    page.insert_text((LEFT_X, y), "To,", fontsize=SZ, fontname=fonts.bold_name, color=COLOR_BLACK)
    y += 15.0
    for line in _wrap_text(org_name, fonts.bold_font, SZ, RIGHT_X - LEFT_X):
        page.insert_text((LEFT_X, y), line, fontsize=SZ, fontname=fonts.bold_name, color=COLOR_BLACK)
        y += 14.4
    for line in _wrap_text(recipient_addr, fonts.reg_font, SZ, RIGHT_X - LEFT_X):
        if line:
            page.insert_text((LEFT_X, y), line, fontsize=SZ, fontname=fonts.reg_name, color=COLOR_BLACK)
        y += 14.5

    # 3. Attn block (exact +16.3pt paragraph gap after recipient address -> y=273.37 baseline)
    attn_raw_lines = _format_attn_lines(attn_contacts)
    attn_x = 86.4
    attn_w = RIGHT_X - attn_x
    if attn_raw_lines:
        y += 16.3
        page.insert_text((LEFT_X, y), "Attn:", fontsize=SZ, fontname=fonts.bold_name, color=COLOR_NAVY)
        for idx, raw_line in enumerate(attn_raw_lines):
            wrapped = _wrap_text(raw_line, fonts.reg_font, SZ, attn_w)
            for w_i, wline in enumerate(wrapped):
                page.insert_text((attn_x, y), wline, fontsize=SZ, fontname=fonts.reg_name, color=COLOR_BLACK)
                y += LINE_H
            if idx % 2 == 1 and idx < len(attn_raw_lines) - 1:
                y += 2.9

    # 4. Subject (matching Harvik_WO_02.pdf y0=329.33 baseline=338.17)
    y += 8.0
    sub_text = subject if subject.lower().startswith("sub:") else f"Sub: {subject}"
    for line in _wrap_text(sub_text, fonts.bold_font, SZ, RIGHT_X - LEFT_X):
        page.insert_text((LEFT_X, y), line, fontsize=SZ, fontname=fonts.bold_name, color=COLOR_NAVY)
        y += LINE_H

    # Grey horizontal divider (y=360.05 in Harvik_WO_02.pdf)
    y = y - LINE_H + 8.44
    page.draw_rect(pymupdf.Rect(RULE_LEFT, y, RULE_RIGHT, y + 0.48), color=None, fill=COLOR_GRAY_RULE)
    y += 19.5

    # 5. Greeting & Project Introduction (y0=370.73 -> baseline 379.57)
    page.insert_text((LEFT_X, y), greeting, fontsize=SZ, fontname=fonts.reg_name, color=COLOR_BLACK)
    y += 18.4

    # Compose project paragraph preserving exact Harvik_WO_02 phrasing
    full_intro = intro_para.replace("{{project_title}}", project_title)
    if project_title and project_title not in full_intro:
        full_intro = f"{full_intro.rstrip('.')} “{project_title}”." if full_intro else f"Project titled “{project_title}”."
    if project_desc:
        full_intro = f"{full_intro} {project_desc}".strip()

    for line in _wrap_text(full_intro, fonts.reg_font, SZ, RIGHT_X - LEFT_X):
        if y > BODY_MAX_Y - 30:
            page = new_continuation_page()
            y = 146.5
        page.insert_text((LEFT_X, y), line, fontsize=SZ, fontname=fonts.reg_name, color=COLOR_BLACK)
        y += LINE_H

    # Table starts 10.5pt below last intro baseline (y=435.31 in Harvik_WO_02.pdf)
    y = y - LINE_H + 10.5

    # 6. Work Description & Amount Table
    def draw_table_header(p: pymupdf.Page, top_y: float) -> float:
        hdr_h = 22.32
        hdr_rect = pymupdf.Rect(COL_SNO_X0, top_y, COL_AMT_X1, top_y + hdr_h)
        p.draw_rect(hdr_rect, color=COLOR_BLUE_RULE, fill=COLOR_NAVY, width=0.48)
        p.draw_line((COL_SNO_X1, top_y), (COL_SNO_X1, top_y + hdr_h), color=COLOR_BLUE_RULE, width=0.48)
        p.draw_line((COL_AMT_X0, top_y), (COL_AMT_X0, top_y + hdr_h), color=COLOR_BLUE_RULE, width=0.48)
        ty = top_y + 15.55
        p.insert_text((61.0, ty), "S.No.", fontsize=SZ, fontname=fonts.bold_name, color=COLOR_WHITE)
        p.insert_text((101.7, ty), "Work Description", fontsize=SZ, fontname=fonts.bold_name, color=COLOR_WHITE)
        amt_hdr = "Amount (INR)"
        aw = fonts.bold_font.text_length(amt_hdr, fontsize=SZ)
        p.insert_text((555.9 - aw, ty), amt_hdr, fontsize=SZ, fontname=fonts.bold_name, color=COLOR_WHITE)
        return top_y + hdr_h

    y = draw_table_header(page, y)

    desc_max_w = COL_AMT_X0 - 101.7 - 6.0
    for item in items:
        desc_lines = _wrap_text(item["description"], fonts.reg_font, SZ, desc_max_w)
        row_h = max(22.0, 6.1 + len(desc_lines) * LINE_H + 1.8)
        if y + row_h > BODY_MAX_Y - 30:
            page = new_continuation_page()
            y = draw_table_header(page, 146.5)

        row_rect = pymupdf.Rect(COL_SNO_X0, y, COL_AMT_X1, y + row_h)
        page.draw_rect(row_rect, color=COLOR_BLUE_RULE, fill=None, width=0.48)
        page.draw_line((COL_SNO_X1, y), (COL_SNO_X1, y + row_h), color=COLOR_BLUE_RULE, width=0.48)
        page.draw_line((COL_AMT_X0, y), (COL_AMT_X0, y + row_h), color=COLOR_BLUE_RULE, width=0.48)

        text_y = y + 15.0
        page.insert_text((66.1, text_y), item["sno"], fontsize=SZ, fontname=fonts.reg_name, color=COLOR_BLACK)
        for dl_i, dline in enumerate(desc_lines):
            page.insert_text(
                (101.7, text_y + dl_i * LINE_H),
                dline,
                fontsize=SZ,
                fontname=fonts.reg_name,
                color=COLOR_BLACK,
            )
        aw = fonts.reg_font.text_length(item["amount_formatted"], fontsize=SZ)
        page.insert_text(
            (555.9 - aw, text_y),
            item["amount_formatted"],
            fontsize=SZ,
            fontname=fonts.reg_name,
            color=COLOR_BLACK,
        )
        y += row_h

    # Total Row (#EAF1F8 fill)
    tot_h = 22.44
    if y + tot_h > BODY_MAX_Y:
        page = new_continuation_page()
        y = 146.5
    tot_rect = pymupdf.Rect(COL_SNO_X0, y, COL_AMT_X1, y + tot_h)
    page.draw_rect(tot_rect, color=COLOR_BLUE_RULE, fill=COLOR_TOTAL_BG, width=0.48)
    page.draw_line((COL_SNO_X1, y), (COL_SNO_X1, y + tot_h), color=COLOR_BLUE_RULE, width=0.48)
    page.draw_line((COL_AMT_X0, y), (COL_AMT_X0, y + tot_h), color=COLOR_BLUE_RULE, width=0.48)
    ty = y + 15.55
    page.insert_text((101.7, ty), "Total Amount", fontsize=SZ, fontname=fonts.bold_name, color=COLOR_NAVY)
    tw = fonts.bold_font.text_length(total_formatted, fontsize=SZ)
    page.insert_text((555.9 - tw, ty), total_formatted, fontsize=SZ, fontname=fonts.bold_name, color=COLOR_NAVY)
    y += tot_h

    # 7. Amount in words + Dynamic Terms & Conditions + Signature & Stamp Block
    if y + 40.0 > BODY_MAX_Y:
        page = new_continuation_page()
        y = 146.5

    y += 16.04
    words_line = f"(Amount in words: {amount_words})"
    for line in _wrap_text(words_line, fonts.italic_font, SZ, RIGHT_X - LEFT_X):
        if y > BODY_MAX_Y - 12:
            page = new_continuation_page()
            y = 146.5
        page.insert_text((LEFT_X, y), line, fontsize=SZ, fontname=fonts.italic_name, color=COLOR_MUTED)
        y += LINE_H

    # Editable Terms & Conditions (defaults to Harvik_WO_02.pdf conditions if omitted)
    raw_terms = data.get("terms_conditions")
    if raw_terms is None:
        terms_list = list(DEFAULT_TERMS)
    else:
        terms_list = list(raw_terms)

    if terms_list:
        # Ensure heading + first term don't orphan at bottom of page
        if y + 52.0 > BODY_MAX_Y:
            page = new_continuation_page()
            y = 146.5

        y += 9.8
        page.insert_text((LEFT_X, y), "Terms & Conditions:", fontsize=SZ, fontname=fonts.bold_name, color=COLOR_NAVY)
        y += 4.5
        page.draw_rect(pymupdf.Rect(RULE_LEFT, y, RULE_RIGHT, y + 0.48), color=None, fill=COLOR_BLUE_RULE)
        y += 15.6

        num_counter = 0
        for term in terms_list:
            kind = str(term.get("kind") or "numbered").strip().lower()
            label = str(term.get("label") or "").strip()
            body_txt = str(term.get("text") or "").strip()
            if not label and not body_txt:
                continue

            if kind == "paragraph":
                para_text = f"{label} {body_txt}".strip() if label else body_txt
                wrapped = _wrap_text(para_text, fonts.reg_font, SZ, RIGHT_X - LEFT_X)
                needed_h = max(15.3, len(wrapped) * LINE_H + 3.0)
                if y + needed_h > BODY_MAX_Y:
                    page = new_continuation_page()
                    y = 146.5
                for pline in wrapped:
                    page.insert_text((LEFT_X, y), pline, fontsize=SZ, fontname=fonts.reg_name, color=COLOR_BLACK)
                    y += LINE_H
                y += 3.0
                continue

            # Numbered condition (automatic 1., 2., 3., ... preserving bold navy label + wrapped text)
            num_counter += 1
            term_x = 86.4
            term_max_w = RIGHT_X - term_x
            if label:
                lw = fonts.bold_font.text_length(label, fontsize=SZ)
                first_line_max = max(40.0, term_max_w - lw - 2.6)
                words = body_txt.split()
                cur_line = ""
                rest_idx = 0
                for w_i, w in enumerate(words):
                    cand = f"{cur_line} {w}".strip()
                    if fonts.reg_font.text_length(cand, fontsize=SZ) <= first_line_max:
                        cur_line = cand
                        rest_idx = w_i + 1
                    else:
                        break
                remaining_text = " ".join(words[rest_idx:])
                cont_lines = _wrap_text(remaining_text, fonts.reg_font, SZ, term_max_w) if remaining_text else []
                total_lines = 1 + len(cont_lines)
            else:
                cur_line = ""
                cont_lines = _wrap_text(body_txt, fonts.reg_font, SZ, term_max_w)
                total_lines = max(1, len(cont_lines))

            needed_h = max(15.3, total_lines * LINE_H + 1.9)
            if y + needed_h > BODY_MAX_Y:
                page = new_continuation_page()
                y = 146.5

            page.insert_text((68.4, y), f"{num_counter}.", fontsize=SZ, fontname=fonts.reg_name, color=COLOR_BLACK)
            if label:
                page.insert_text((term_x, y), label, fontsize=SZ, fontname=fonts.bold_name, color=COLOR_NAVY)
                if cur_line:
                    lw = fonts.bold_font.text_length(label, fontsize=SZ)
                    page.insert_text((term_x + lw + 2.6, y), cur_line, fontsize=SZ, fontname=fonts.reg_name, color=COLOR_BLACK)
                y += LINE_H
                for cl in cont_lines:
                    page.insert_text((term_x, y), cl, fontsize=SZ, fontname=fonts.reg_name, color=COLOR_BLACK)
                    y += LINE_H
                y += 1.9
            else:
                for cl in cont_lines:
                    page.insert_text((term_x, y), cl, fontsize=SZ, fontname=fonts.reg_name, color=COLOR_BLACK)
                    y += LINE_H
                y += 1.9

    # 8. Signature & Stamp Block (y=633.22 y0 -> baseline 642.06 in Harvik_WO_02.pdf)
    if y + 78.0 > BODY_MAX_Y:
        page = new_continuation_page()
        y = 146.5

    y += 23.5
    page.insert_text((LEFT_X, y), "Signature:", fontsize=SZ, fontname=fonts.bold_name, color=COLOR_NAVY)

    sig_rect = pymupdf.Rect(96.32, y + 11.2, 266.48, y + 39.2)
    stamp_rect = pymupdf.Rect(276.15, y - 10.8, 341.44, y + 52.4)
    page.insert_image(sig_rect, filename=str(asset_paths["signature"]), keep_proportion=True)
    page.insert_image(stamp_rect, filename=str(asset_paths["stamp"]), keep_proportion=True)

    out_doc.save(str(output_pdf_path), garbage=3, deflate=True)
    page_count = len(out_doc)
    out_doc.close()
    letterhead_src.close()

    return {
        "pdf_path": str(output_pdf_path),
        "page_count": page_count,
        "total_amount": float(total_amt),
        "total_formatted": total_formatted,
        "amount_in_words": amount_words,
    }
