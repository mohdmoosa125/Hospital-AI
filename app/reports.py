"""Bounded local PDF processing. No files, free text or values sent to a model."""
import logging
import re
from threading import Lock

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from app.bill_analyzer import pytesseract, is_ocr_available
from app.services.llm.openrouter_client import choose

router = APIRouter()
pdf_lock = Lock()  # PDFium is not thread safe.
terms = {
    "ha?emoglobin|hb|hgb": ("Haemoglobin", "Protein that carries oxygen", "ऑक्सीजन ले जाने वाला प्रोटीन"),
    "wbc|white blood cells?": ("WBC", "White blood cells help fight infection", "सफेद रक्त कोशिकाएँ संक्रमण से लड़ती हैं"),
    "platelets?": ("Platelets", "Cells involved in clotting", "खून का थक्का बनने में मदद करती हैं"),
    "rbc|red blood cells?": ("RBC", "Red blood cells carry oxygen", "लाल रक्त कोशिकाएँ ऑक्सीजन ले जाती हैं"),
}


def extract(data):
    import pypdfium2 as pdf
    pages = []
    with pdf_lock, pdf.PdfDocument(data) as doc:
        if not 1 <= len(doc) <= 4:
            raise ValueError()
        for page in doc:
            if not 1 <= min(page.get_size()) or max(page.get_size()) > 1500:
                raise ValueError()
            text = page.get_textpage().get_text_bounded().strip()
            if not text:
                if not is_ocr_available():
                    raise HTTPException(503, "OCR unavailable. Use a text PDF.")
                text = pytesseract.image_to_string(page.render(scale=2).to_pil(), lang="eng", timeout=8)
            pages.append(text[:12000])
    return pages


def summarize(data, hi):
    try:
        pages = extract(data)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Use a readable, unlocked PDF of 1–4 standard pages.") from None
    rows = []
    for number, page in enumerate(pages, 1):
        for pattern, (name, en, hindi) in terms.items():
            for match in re.finditer(rf"(?im)^\s*(?:{pattern})\b(?: count)?[ \t:=-]+(\d[\d,.]*[ \t]*(?:g/dl|/u[lL]|/µl|/mm3|cells/µl|x10\^\d+/L)?)(?=\s|$)", page):
                rows.append(dict(page=number, term=name, value=match[1].strip(), meaning=hindi if hi else en))
    if not rows or len(rows) > 40:
        raise HTTPException(422, "Use a sample CBC with labelled values for Hb, WBC, RBC or platelets.")
    title, mode = choose("blood_count", ["रक्त गणना के मान", "रक्त जाँच का सारांश"] if hi else
                         ["Blood count values for review", "Blood count summary"])
    logging.getLogger("uvicorn.error").info("Sample CBC summary completed")
    return dict(title=title, mode=mode, rows=rows)


@router.post("/api/medical-documents/summarize")
async def report(request: Request):
    if request.headers.get("x-sample-consent") != "yes":
        raise HTTPException(403, "Sample consent required.")
    if request.headers.get("content-type") != "application/pdf":
        raise HTTPException(415, "PDF required.")
    data = bytearray()
    async for block in request.stream():
        if len(data) + len(block) > 2097152:
            raise HTTPException(413, "Maximum 2 MB.")
        data.extend(block)
    if not data.startswith(b"%PDF-"):
        raise HTTPException(422, "Invalid PDF.")
    return await run_in_threadpool(summarize, bytes(data), request.query_params.get("locale") == "hi")
