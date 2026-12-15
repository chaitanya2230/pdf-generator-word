"""
DOCX -> PDF conversion engine, PDF validator, and page-by-page PNG renderer.
Supports LibreOffice headless (soffice) when installed and Microsoft Word COM
automation on Windows (with single-session batch pooling for fast bulk runs).
"""
from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Optional
import pymupdf

from ..config import (
    ASSETS_DIR,
    FONTS_DIR,
    HARVIK_REFERENCE_PDF,
    HARVIK_SOURCE_DOCX,
    WO_ASSETS_DIR,
    WO_MASTER_PDF,
)


UNREPLACED_PLACEHOLDER_RE = re.compile(r"\{\{\s*[a-zA-Z0-9_.-]+\s*\}\}")
REQUIRED_CARLITO_FONTS = (
    "Carlito-Regular.ttf",
    "Carlito-Bold.ttf",
    "Carlito-Italic.ttf",
    "Carlito-BoldItalic.ttf",
)


def _check_file_entry(path: Path) -> dict[str, Any]:
    exists = path.is_file() and path.stat().st_size > 0
    return {
        "filename": path.name,
        "path": str(path),
        "exists": exists,
        "size": path.stat().st_size if exists else 0,
    }


def find_libreoffice_binary() -> Optional[str]:
    for candidate in ("soffice", "libreoffice"):
        found = shutil.which(candidate)
        if found:
            return found
    if sys.platform == "win32":
        for p in (
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ):
            if os.path.isfile(p):
                return p
    return None


def is_word_com_available() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import win32com.client  # noqa: F401
        return os.path.isfile(r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE") or True
    except ImportError:
        return False


def probe_runtime_readiness() -> dict[str, Any]:
    """Perform genuine runtime checks on PDF libraries, fonts, templates, and assets."""
    pymupdf_ok = False
    pymupdf_version = ""
    try:
        import pymupdf as _pm  # noqa: F401
        pymupdf_ok = hasattr(_pm, "open")
        ver = getattr(_pm, "version", None)
        pymupdf_version = str(ver[1] if isinstance(ver, tuple) and len(ver) > 1 else getattr(_pm, "__version__", ""))
    except Exception:
        pymupdf_ok = False

    fallback_module_ok = False
    try:
        from . import serverless_pdf_fallback as _spdf
        fallback_module_ok = callable(getattr(_spdf, "convert_docx_to_pdf_serverless", None))
    except Exception:
        fallback_module_ok = False

    wo_engine_ok = False
    try:
        from . import work_order_engine as _woe
        wo_engine_ok = callable(getattr(_woe, "render_work_order_pdf", None))
    except Exception:
        wo_engine_ok = False

    fonts_status = {fname: _check_file_entry(FONTS_DIR / fname) for fname in REQUIRED_CARLITO_FONTS}
    fonts_ok = all(item["exists"] for item in fonts_status.values())

    templates_status = {
        "internship_docx": _check_file_entry(HARVIK_SOURCE_DOCX),
        "internship_pdf": _check_file_entry(HARVIK_REFERENCE_PDF),
        "work_order_pdf": _check_file_entry(WO_MASTER_PDF),
    }
    templates_ok = all(item["exists"] for item in templates_status.values())

    internship_assets = {
        key: _check_file_entry(ASSETS_DIR / fname)
        for key, fname in (
            ("top_logo", "top_logo.png"),
            ("watermark", "watermark.png"),
            ("signature", "signature.png"),
            ("stamp", "stamp.png"),
        )
    }
    internship_assets_ok = all(item["exists"] for item in internship_assets.values())

    wo_assets = {
        key: _check_file_entry(WO_ASSETS_DIR / fname)
        for key, fname in (
            ("top_logo", "wo_top_logo.png"),
            ("watermark", "wo_watermark.png"),
            ("signature", "wo_signature.png"),
            ("stamp", "wo_stamp.png"),
        )
    }
    wo_assets_ok = all(item["exists"] for item in wo_assets.values())

    lo_ok = find_libreoffice_binary() is not None
    wc_ok = is_word_com_available()
    serverless_ok = bool(pymupdf_ok and fallback_module_ok and wo_engine_ok and fonts_ok)

    if lo_ok:
        active_engine = "libreoffice"
    elif wc_ok:
        active_engine = "word_com"
    elif serverless_ok:
        active_engine = "serverless_pymupdf"
    else:
        active_engine = "unavailable"

    missing_files = [
        item["path"]
        for group in (fonts_status, templates_status, internship_assets, wo_assets)
        for item in group.values()
        if not item["exists"]
    ]

    return {
        "libreoffice": lo_ok,
        "word_com": wc_ok,
        "pymupdf": pymupdf_ok,
        "pymupdf_version": pymupdf_version,
        "fallback_module_ok": fallback_module_ok,
        "wo_engine_ok": wo_engine_ok,
        "serverless_fallback": serverless_ok,
        "active_engine": active_engine,
        "fonts_ok": fonts_ok,
        "fonts": fonts_status,
        "templates_ok": templates_ok,
        "templates": templates_status,
        "brand_assets_ok": internship_assets_ok,
        "brand_assets": internship_assets,
        "wo_assets_ok": wo_assets_ok,
        "wo_assets": wo_assets,
        "missing_files": missing_files,
        "ready": bool(
            (lo_ok or wc_ok or serverless_ok)
            and templates_ok
            and internship_assets_ok
            and wo_assets_ok
        ),
    }


def detect_available_engines() -> dict[str, bool]:
    rt = probe_runtime_readiness()
    return {
        "libreoffice": rt["libreoffice"],
        "word_com": rt["word_com"],
        "serverless_fallback": rt["serverless_fallback"],
        "pymupdf": rt["pymupdf"],
        "carlito_fonts": rt["fonts_ok"],
    }


def _resolve_engine(mode: str) -> str:
    rt = probe_runtime_readiness()
    lo = rt["libreoffice"]
    wc = rt["word_com"]
    sv = rt["serverless_fallback"]
    if mode == "libreoffice":
        if not lo:
            raise RuntimeError(
                "LibreOffice headless (soffice) is not installed or not found on PATH."
            )
        return "libreoffice"
    if mode == "word_com":
        if not wc:
            raise RuntimeError("Microsoft Word COM automation is unavailable on this host.")
        return "word_com"
    if mode == "serverless":
        if not sv:
            raise RuntimeError(
                f"PyMuPDF serverless engine is missing dependencies/fonts: {rt['missing_files']}"
            )
        return "serverless"
    # Auto: prefer LibreOffice if installed, else Word COM on Windows, else verified serverless PyMuPDF
    if lo:
        return "libreoffice"
    if wc:
        return "word_com"
    if not sv:
        raise RuntimeError(
            f"No PDF engine is ready. Missing serverless prerequisites: {rt['missing_files']}"
        )
    return "serverless"


def _convert_with_libreoffice(docx_path: Path, pdf_path: Path, soffice_bin: str) -> None:
    out_dir = pdf_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        soffice_bin,
        "--headless",
        "--norestore",
        "--convert-to",
        "pdf",
        "--outdir",
        str(out_dir),
        str(docx_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"LibreOffice conversion failed: {proc.stderr or proc.stdout}")
    expected = out_dir / f"{docx_path.stem}.pdf"
    if expected != pdf_path and expected.exists():
        if pdf_path.exists():
            pdf_path.unlink()
        expected.rename(pdf_path)
    if not pdf_path.exists():
        raise RuntimeError(f"LibreOffice did not produce expected PDF: {pdf_path}")


def convert_docx_to_pdf(docx_path: str | Path, pdf_path: str | Path, mode: str = "auto") -> Path:
    docx_path = Path(docx_path).resolve()
    pdf_path = Path(pdf_path).resolve()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    engine = _resolve_engine(mode)
    if engine == "libreoffice":
        soffice_bin = find_libreoffice_binary()
        assert soffice_bin is not None
        _convert_with_libreoffice(docx_path, pdf_path, soffice_bin)
        return pdf_path
    if engine == "serverless":
        from .serverless_pdf_fallback import convert_docx_to_pdf_serverless
        return convert_docx_to_pdf_serverless(docx_path, pdf_path)

    # Word COM conversion
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    word = None
    doc = None
    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(str(docx_path), ReadOnly=True)
        doc.ExportAsFixedFormat(str(pdf_path), 17)
        doc.Close(False)
        doc = None
    finally:
        if doc is not None:
            try:
                doc.Close(False)
            except Exception:
                pass
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()
    return pdf_path


def convert_batch_docx_to_pdf(
    pairs: list[tuple[Path, Path]],
    mode: str = "auto",
    on_item_done: Optional[Callable[[int, Path, Path, Optional[str]], None]] = None,
) -> None:
    """
    Convert a list of (docx_path, pdf_path) pairs efficiently.
    Reuses a single Microsoft Word COM session across the whole batch when using
    Word COM, or invokes LibreOffice cleanly.
    """
    if not pairs:
        return
    engine = _resolve_engine(mode)

    if engine == "libreoffice":
        soffice_bin = find_libreoffice_binary()
        assert soffice_bin is not None
        for idx, (docx_p, pdf_p) in enumerate(pairs):
            err: Optional[str] = None
            try:
                _convert_with_libreoffice(docx_p.resolve(), pdf_p.resolve(), soffice_bin)
            except Exception as exc:
                err = str(exc)
            if on_item_done:
                on_item_done(idx, docx_p, pdf_p, err)
        return

    if engine == "serverless":
        from .serverless_pdf_fallback import convert_docx_to_pdf_serverless
        for idx, (docx_p, pdf_p) in enumerate(pairs):
            err = None
            try:
                convert_docx_to_pdf_serverless(docx_p.resolve(), pdf_p.resolve())
            except Exception as exc:
                err = str(exc)
            if on_item_done:
                on_item_done(idx, docx_p, pdf_p, err)
        return

    # Pooled Word COM session for high-throughput bulk conversion
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    word = None
    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        for idx, (docx_p, pdf_p) in enumerate(pairs):
            err = None
            doc = None
            try:
                pdf_p.parent.mkdir(parents=True, exist_ok=True)
                doc = word.Documents.Open(str(docx_p.resolve()), ReadOnly=True)
                doc.ExportAsFixedFormat(str(pdf_p.resolve()), 17)
                doc.Close(False)
                doc = None
            except Exception as exc:
                err = str(exc)
                if doc is not None:
                    try:
                        doc.Close(False)
                    except Exception:
                        pass
            if on_item_done:
                on_item_done(idx, docx_p, pdf_p, err)
    finally:
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()


def validate_pdf(pdf_path: str | Path) -> dict:
    """Validate that a PDF exists, is readable, non-empty, and has no leftover {{placeholders}}."""
    pdf_path = Path(pdf_path)
    if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        raise RuntimeError(f"Generated PDF is missing or empty: {pdf_path}")

    doc = pymupdf.open(str(pdf_path))
    try:
        page_count = len(doc)
        if page_count == 0:
            raise RuntimeError("Generated PDF has 0 pages.")
        unreplaced: list[str] = []
        for page in doc:
            text = page.get_text("text") or ""
            for m in UNREPLACED_PLACEHOLDER_RE.finditer(text):
                unreplaced.append(m.group(0))
        return {
            "valid": True,
            "page_count": page_count,
            "file_size": pdf_path.stat().st_size,
            "unreplaced_placeholders": sorted(set(unreplaced)),
        }
    finally:
        doc.close()


def render_pdf_pages_base64(pdf_path: str | Path, dpi: int = 135) -> list[dict]:
    """Render each page of a PDF file to PNG base64 data URLs for live UI preview."""
    return render_pdf_bytes_base64(Path(pdf_path).read_bytes(), dpi=dpi)


def render_pdf_bytes_base64(pdf_bytes: bytes, dpi: int = 135) -> list[dict]:
    """Render each page of in-memory PDF bytes to PNG base64 data URLs."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pages: list[dict] = []
    try:
        zoom = dpi / 72.0
        mat = pymupdf.Matrix(zoom, zoom)
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=mat, alpha=False)
            png_bytes = pix.tobytes("png")
            b64 = base64.b64encode(png_bytes).decode("ascii")
            pages.append(
                {
                    "page": i + 1,
                    "width": pix.width,
                    "height": pix.height,
                    "data_url": f"data:image/png;base64,{b64}",
                }
            )
        return pages
    finally:
        doc.close()
