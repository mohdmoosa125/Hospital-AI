"""Zero-dependency, in-memory PDF-1.4 generator for Aarogyam Care Plan reports.

Privacy & safety invariants:
- Processes strictly in RAM (bytes returned directly with Cache-Control: no-store).
- Never persists plans, milestones, or generated PDFs to disk or logs.
- Built-in PDF Type1 Helvetica uses WinAnsi/ASCII; non-Latin characters are
  replaced cleanly so readers never see corrupted bytes, and Hindi users can
  also use Browser Print -> Save as PDF for full Devanagari rendering.
"""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))


def _pdf_escape(text: str) -> str:
    """Escape text for PDF literal string (...) using safe ASCII."""
    safe = str(text or "").replace("\u20b9", "INR ").replace("\u2013", "-").replace("\u2014", "-")
    safe = safe.encode("ascii", errors="ignore").decode("ascii")
    safe = " ".join(safe.split())
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _fmt_inr_ascii(val: float | int | None) -> str:
    n = int(round(float(val or 0)))
    return f"INR {n:,}"


def _build_pdf_pages(page_streams: list[bytes]) -> bytes:
    """Assemble valid PDF-1.4 document with exact xref offsets."""
    # Object map:
    # 1 = Catalog, 2 = Pages, 3 = Font Helvetica, 4 = Font Helvetica-Bold
    # For each page i: (5 + 2*i) = Page, (6 + 2*i) = Content stream
    objects: list[bytes] = []
    page_ids = [5 + 2 * i for i in range(len(page_streams))]

    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{pid} 0 R" for pid in page_ids).encode("ascii")
    objects.append(b"<< /Type /Pages /Kids [" + kids + b"] /Count " + str(len(page_ids)).encode("ascii") + b" >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    for i, stream in enumerate(page_streams):
        content_id = 6 + 2 * i
        page_obj = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        content_obj = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        )
        objects.append(page_obj)
        objects.append(content_obj)

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii"))
        buf.extend(obj)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    buf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(buf)


def generate_care_plan_pdf(
    items: list[dict[str, Any]],
    *,
    target_budget_inr: float = 0.0,
    district: str = "Bhopal",
) -> bytes:
    """Generate a clean multi-page A4 PDF report for the user's healthcare journey."""
    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    sorted_items = sorted(items, key=lambda x: str(x.get("dueISO") or ""))

    planned_total = sum(float(x.get("plannedINR") or 0) for x in sorted_items)
    paid_total = sum(float(x.get("actualINR") or 0) for x in sorted_items)
    done_count = sum(1 for x in sorted_items if x.get("done"))

    def draw_text(cmds: list[str], x: int, y: int, text: str, *, font: str = "F1", size: int = 10, rgb: tuple[float, float, float] = (0.1, 0.14, 0.18)) -> None:
        r, g, b = rgb
        cmds.append(f"BT {r:.2f} {g:.2f} {b:.2f} rg /{font} {size} Tf 1 0 0 1 {x} {y} Tm ({_pdf_escape(text)}) Tj ET")

    pages: list[bytes] = []
    cmds: list[str] = []

    # Header bar
    cmds.append("0.06 0.22 0.33 rg 0 778 595 64 re f")
    draw_text(cmds, 40, 810, "Aarogyam - Healthcare Journey & Budget Summary", font="F2", size=15, rgb=(1, 1, 1))
    draw_text(cmds, 40, 792, f"Generated locally on {now_ist} | District: {district}", font="F1", size=9, rgb=(0.88, 0.95, 0.93))

    y = 752
    draw_text(cmds, 40, y, "Summary", font="F2", size=12, rgb=(0.06, 0.22, 0.33))
    y -= 18
    summary_line = (
        f"Milestones: {len(sorted_items)} ({done_count} completed)   |   "
        f"Planned: {_fmt_inr_ascii(planned_total)}   |   "
        f"Paid: {_fmt_inr_ascii(paid_total)}"
    )
    draw_text(cmds, 40, y, summary_line, size=10)
    if target_budget_inr > 0:
        y -= 15
        delta = target_budget_inr - max(planned_total, paid_total)
        status_txt = f"Remaining vs cap: {_fmt_inr_ascii(delta)}" if delta >= 0 else f"Shortfall vs cap: {_fmt_inr_ascii(abs(delta))}"
        draw_text(cmds, 40, y, f"Target Budget Cap: {_fmt_inr_ascii(target_budget_inr)}   |   {status_txt}", size=10, rgb=(0.0, 0.43, 0.38) if delta >= 0 else (0.72, 0.16, 0.14))

    y -= 28
    # Table header
    def draw_table_header(yy: int) -> int:
        cmds.append(f"0.90 0.95 0.94 rg 40 {yy - 6} 515 20 re f")
        draw_text(cmds, 46, yy, "Item / Note", font="F2", size=9, rgb=(0.06, 0.22, 0.33))
        draw_text(cmds, 250, yy, "Category", font="F2", size=9, rgb=(0.06, 0.22, 0.33))
        draw_text(cmds, 325, yy, "Due", font="F2", size=9, rgb=(0.06, 0.22, 0.33))
        draw_text(cmds, 390, yy, "Status", font="F2", size=9, rgb=(0.06, 0.22, 0.33))
        draw_text(cmds, 445, yy, "Planned", font="F2", size=9, rgb=(0.06, 0.22, 0.33))
        draw_text(cmds, 502, yy, "Paid", font="F2", size=9, rgb=(0.06, 0.22, 0.33))
        return yy - 22

    y = draw_table_header(y)
    if not sorted_items:
        draw_text(cmds, 46, y, "No milestones added yet.", size=9, rgb=(0.35, 0.4, 0.45))
        y -= 18

    for it in sorted_items:
        if y < 84:
            draw_text(cmds, 40, 42, "Aarogyam informational summary - confirm fees and schedules directly. Emergency: 112.", size=8, rgb=(0.4, 0.45, 0.5))
            pages.append("\n".join(cmds).encode("ascii"))
            cmds = []
            y = 790
            y = draw_table_header(y)

        label = str(it.get("label") or "")[:36]
        note = str(it.get("note") or "")[:48]
        kind = str(it.get("kind") or "Visit")[:12]
        due = str(it.get("dueISO") or "-")[:10]
        status_str = "Done" if it.get("done") else "Open"
        p_inr = _fmt_inr_ascii(it.get("plannedINR") or 0)
        a_inr = _fmt_inr_ascii(it.get("actualINR") or 0)

        draw_text(cmds, 46, y, label or "(Item)", font="F2", size=9)
        draw_text(cmds, 250, y, kind, size=8.5)
        draw_text(cmds, 325, y, due, size=8.5)
        draw_text(cmds, 390, y, status_str, size=8.5, rgb=(0.11, 0.42, 0.2) if it.get("done") else (0.15, 0.25, 0.35))
        draw_text(cmds, 445, y, p_inr, size=8.5)
        draw_text(cmds, 502, y, a_inr, size=8.5)
        y -= 14
        if note:
            draw_text(cmds, 50, y, note, size=8, rgb=(0.38, 0.44, 0.49))
            y -= 12
        cmds.append(f"0.85 0.88 0.90 RG 0.4 w 40 {y + 6} m 555 {y + 6} l S")
        y -= 6

    draw_text(
        cmds,
        40,
        56,
        "Disclaimer: Informational personal budget summary only. Not a diagnosis, prescription, or binding hospital quote.",
        size=8,
        rgb=(0.35, 0.4, 0.45),
    )
    draw_text(
        cmds,
        40,
        42,
        "Confirm services, inclusions, eligibility (beneficiary.nha.gov.in / 14555) and slots directly. Emergency: 112.",
        size=8,
        rgb=(0.35, 0.4, 0.45),
    )
    pages.append("\n".join(cmds).encode("ascii"))
    return _build_pdf_pages(pages)
