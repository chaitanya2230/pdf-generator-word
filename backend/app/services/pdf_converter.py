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
from typing import Callable, Optional
import pymupdf


UNREPLACED_PLACEHOLDER_RE = re.compile(r"\{\{\s*[a-zA-Z0-9_.-]+\s*\}\}")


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


def detect_available_engines() -> dict[str, bool]:
    return {
        "libreoffice": find_libreoffice_binary() is not None,
        "word_com": is_word_com_available(),
        "serverless_fallback": True,
    }


def _resolve_engine(mode: str) -> str:
    lo = find_libreoffice_binary()
    wc = is_word_com_available()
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
        return "serverless"
    # Auto: prefer LibreOffice if installed, else Word COM on Windows, else serverless PyMuPDF fallback
    if lo:
        return "libreoffice"
    if wc:
        return "word_com"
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
