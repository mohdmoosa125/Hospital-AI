"""PDF integrity validator, native text extractor, and optional Tesseract OCR fallback."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from Scraper.cleaning.text_cleaner import clean_text, readable_char_ratio

try:
    import pypdfium2 as pdfium
except ImportError:  # pragma: no cover
    pdfium = None  # type: ignore[assignment]

try:
    import pytesseract
except ImportError:  # pragma: no cover
    pytesseract = None  # type: ignore[assignment]


def ocr_available() -> bool:
    return bool(pytesseract is not None and shutil.which("tesseract"))


def validate_and_extract_pdf(
    pdf_path: Path,
    *,
    min_pages: int = 1,
    max_pages: int = 1500,
    min_chars_per_page: int = 40,
    enable_ocr: bool = True,
    ocr_lang: str = "eng+hin",
    max_ocr_pages: int = 5,
) -> dict[str, Any]:
    if not pdf_path.is_file():
        return {"valid": False, "reason": "file_missing", "pages": []}
    size = pdf_path.stat().st_size
    if size == 0:
        return {"valid": False, "reason": "empty_file", "pages": []}
    if not pdf_path.read_bytes()[:5].startswith(b"%PDF-"):
        return {"valid": False, "reason": "invalid_pdf_magic", "pages": []}
    if pdfium is None:
        return {"valid": False, "reason": "pypdfium2_unavailable", "pages": []}

    pages_out: list[dict[str, Any]] = []
    ocr_pages = 0
    ocr_needed_count = 0
    try:
        doc = pdfium.PdfDocument(str(pdf_path))
        page_count = len(doc)
        if page_count < min_pages or page_count > max_pages:
            doc.close()
            return {
                "valid": False,
                "reason": f"page_count_out_of_range:{page_count}",
                "page_count": page_count,
                "pages": [],
            }

        for idx in range(page_count):
            page = doc[idx]
            tp = page.get_textpage()
            raw_text = tp.get_text_bounded() or ""
            tp.close()
            cleaned = clean_text(raw_text)
            method = "native_pypdfium2"

            if len(cleaned) < min_chars_per_page:
                ocr_needed_count += 1
                if enable_ocr and ocr_available() and ocr_pages < max_ocr_pages:
                    try:
                        img = page.render(scale=2).to_pil()
                        ocr_text = pytesseract.image_to_string(img, lang=ocr_lang, timeout=15)
                        cleaned_ocr = clean_text(ocr_text)
                        if len(cleaned_ocr) > len(cleaned):
                            cleaned = cleaned_ocr
                            method = "tesseract_ocr"
                            ocr_pages += 1
                    except Exception:
                        pass

            pages_out.append({
                "page_number": idx + 1,
                "text": cleaned,
                "char_count": len(cleaned),
                "readable_ratio": round(readable_char_ratio(cleaned), 3),
                "extraction_method": method,
            })
        doc.close()
    except Exception as exc:
        return {"valid": False, "reason": f"corrupt_pdf:{exc}", "pages": []}

    full_text = "\n\n".join(p["text"] for p in pages_out if p["text"])
    avg_chars = (len(full_text) / page_count) if page_count else 0.0
    avg_readable = (
        sum(p["readable_ratio"] for p in pages_out if p["char_count"] > 0)
        / max(1, sum(1 for p in pages_out if p["char_count"] > 0))
    )
    ocr_required = ocr_needed_count == page_count or (ocr_needed_count > 0 and avg_chars < min_chars_per_page)

    return {
        "valid": True,
        "reason": "ok",
        "page_count": page_count,
        "total_chars": len(full_text),
        "avg_chars_per_page": round(avg_chars, 1),
        "readable_ratio": round(avg_readable, 3),
        "ocr_required": ocr_required,
        "ocr_needed_pages": ocr_needed_count,
        "ocr_processed_pages": ocr_pages,
        "ocr_engine_available": ocr_available(),
        "pages": pages_out,
        "full_text": full_text,
    }
