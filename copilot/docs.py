"""File validation, text extraction, chunking, field extraction, reminders."""
import io, re, hashlib
from datetime import date, timedelta
from typing import Optional
import pandas as pd
from pydantic import BaseModel, ConfigDict, field_validator

MAX_BYTES = 10 * 1024 * 1024
IMAGES = (".png", ".jpg", ".jpeg")

def ocr(image):
    try:
        import pytesseract
        return pytesseract.image_to_string(image)
    except Exception as e:
        raise ValueError(f"OCR unavailable or failed ({type(e).__name__}); install Tesseract") from e

def read_pages(name, raw):
    ext = "." + name.lower().rsplit(".", 1)[-1]
    if ext not in (".pdf", *IMAGES): raise ValueError("Unsupported type")
    if not raw: raise ValueError("Empty file")
    if len(raw) > MAX_BYTES: raise ValueError("File exceeds 10 MB")
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            pages = [p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages]
            for i, t in enumerate(pages):
                if not t.strip():
                    from pdf2image import convert_from_bytes
                    pages[i] = ocr(convert_from_bytes(raw, first_page=i+1, last_page=i+1)[0])
        else:
            from PIL import Image
            pages = [ocr(Image.open(io.BytesIO(raw)))]
    except ValueError: raise
    except Exception as e:
        raise ValueError(f"Unreadable or malformed file ({type(e).__name__})") from e
    if not any(p.strip() for p in pages): raise ValueError("No readable text")
    return pages

class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_type: str
    provider: Optional[str] = None
    merchant: Optional[str] = None
    amount: Optional[float] = None
    currency: Optional[str] = None
    category: Optional[str] = None
    due_date: Optional[str] = None
    document_date: Optional[str] = None
    @field_validator("due_date", "document_date")
    @classmethod
    def iso(cls, v):
        if v: date.fromisoformat(v)
        return v

DATE = r"(\d{4}-\d{2}-\d{2}|\d{1,2} [A-Za-z]{3,9} \d{4})"
def _date(label, text):
    m = re.search(rf"(?:{label})\s*:?\s*{DATE}", text, re.I)
    if not m: return None
    d = pd.to_datetime(m[1], errors="coerce")
    return None if pd.isna(d) else d.date().isoformat()

def extract(text):
    """Deterministic, conservative: only labelled values; unknown stays None."""
    low = text.lower()
    kind = next((k for k, w in [("insurance","insur"),("rental","tenant"),("warranty","warranty"),
                 ("bill","due"),("receipt","receipt")] if w in low), "other")
    p = re.search(r"^(?:provider|merchant|insurer|seller)\s*:\s*(.+)$", text, re.I | re.M)
    a = re.search(r"(?:amount due|total|amount)\s*:?\s*(INR|USD|EUR|Rs\.?|₹|\$|€)?\s*([\d,]+(?:\.\d+)?)", text, re.I)
    cur = {"rs":"INR","rs.":"INR","₹":"INR","$":"USD","€":"EUR"}.get((a[1] or "").lower(), a[1]) if a else None
    name = p[1].strip() if p else None
    return Fields(doc_type=kind, provider=name, merchant=name, amount=float(a[2].replace(",","")) if a else None,
        currency=cur, category="internet" if re.search("broadband|internet", low) else None,
        due_date=_date("due date|due on|pay by", text), document_date=_date("bill date|invoice date|purchase date|date", text))

def chunk(name, pages, size=700):
    """Split on headings/blank lines, never across pages."""
    f = extract("\n".join(pages))
    version = hashlib.sha256("".join(pages).encode()).hexdigest()[:8]
    out = []
    for n, page in enumerate(pages, 1):
        buf = ""
        for block in re.split(r"\n\s*\n|\n(?=(?:\d+\.|Section )\s*[A-Z])", page):
            while len(block) > size:
                cut = block.rfind(" ", 0, size); cut = cut if cut > 0 else size
                if buf: out.append((n, buf)); buf = ""
                out.append((n, block[:cut])); block = block[cut:]
            if buf and len(buf) + len(block) > size: out.append((n, buf)); buf = ""
            buf = f"{buf}\n{block}".strip()
        if buf: out.append((n, buf))
    return [{"text": t, "source": name, "page": n, "doc_type": f.doc_type, "provider": f.provider,
             "date": f.document_date, "version": version} for n, t in out]

def reminders(name, pages):
    out = []
    for n, t in enumerate(pages, 1):
        cite = f"{name}, page {n}"
        if d := _date("due date|due on|pay by", t):
            out.append({"kind":"payment due","date":d,"basis":"stated","source":cite})
        start = _date("purchase date|delivery date", t)
        if not start: continue
        for kind, pat, days in [("return window", r"return\w* within (\d+) days", 1),
                                ("warranty end", r"(\d+)[- ]months? (?:limited )?warranty", 0)]:
            if m := re.search(pat, t, re.I):
                s = date.fromisoformat(start)
                end = s + timedelta(int(m[1])) if days else (pd.Timestamp(s) + pd.DateOffset(months=int(m[1]))).date()
                out.append({"kind":kind,"date":end.isoformat(),"basis":"INFERRED from start date + term; please check","source":cite})
    return out
