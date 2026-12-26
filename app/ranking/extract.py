"""Resume / JD text extraction and candidate-sheet loading."""
import csv
import hashlib
import html
import io
import re
import urllib.request
import zipfile
from pathlib import Path

from pypdf import PdfReader

from ..core import files


# ---------------- text extraction ----------------
MIN_TEXT = 200  # a resume with fewer characters than this is probably a scan


def pdf_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((p.extract_text() or "") for p in reader.pages)


def docx_text(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml").decode("utf8", "ignore")
    xml = re.sub(r"</w:p>|<w:br/>|</w:tc>", "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    return html.unescape(text)


def extract_bytes(data: bytes, filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf" or data[:4] == b"%PDF":
        return pdf_text(data)
    if ext == ".docx" or data[:2] == b"PK":
        return docx_text(data)
    return data.decode("utf8", "ignore")


def fingerprint(data: bytes, text: str = "") -> str:
    """A short code that is the same for two copies of a resume, whatever the files are called.

    Made from the words, so a PDF and a Word version can match too. Files without readable text are compared as they are.
    """
    words = " ".join(text.lower().split())
    return hashlib.sha256(words.encode("utf8", "ignore") if len(text) >= MIN_TEXT else data).hexdigest()


def extract_file(path: Path) -> str:
    return clean(extract_bytes(files.read(path), path.name))


def clean(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


# ---------------- Google Drive (public links) ----------------
DRIVE_ID = re.compile(r"(?:/d/|id=)([A-Za-z0-9_-]{20,})")


def fetch_drive(link: str):
    """Download a publicly shared Drive file / Google Doc. Returns (bytes, filename)."""
    m = DRIVE_ID.search(link or "")
    if not m:
        raise ValueError("Unrecognised Drive link")
    fid = m.group(1)
    if "docs.google.com/document" in link:
        url = f"https://docs.google.com/document/d/{fid}/export?format=txt"
        name = f"{fid}.txt"
    else:
        url = f"https://drive.google.com/uc?export=download&id={fid}"
        name = f"{fid}.pdf"
    req = urllib.request.Request(url, headers={"User-Agent": "BeyondHire/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
        cd = r.headers.get("Content-Disposition", "")
    fm = re.search(r'filename="?([^";]+)', cd)
    if fm:
        name = fm.group(1)
    if data[:15].lower().startswith(b"<!doctype html") or data[:6].lower() == b"<html>":
        raise ValueError("Drive file is not public (sharing must be 'Anyone with the link')")
    return data, name


# ---------------- candidate sheet ----------------
COLS = {
    "name": r"^(full\s*)?name$|candidate\s*name|^name\s*of",
    "email": r"e\s?-?mail",
    "phone": r"contact|phone|mobile",
    "branch": r"branch|stream|specialisation|specialization|department",
    "prn": r"\bprn\b",
    "passout": r"pass\s*-?out|graduation\s*year|year\s*of\s*passing",
    "cgpa": r"cgp|gpa|pointer",
    "be_percent": r"(be|b\s?\.?\s?tech|degree).*(%|percent)",
    "resume": r"resume|\bcv\b",
}


def _map_headers(headers):
    mapping = {}
    for i, h in enumerate(headers):
        h = str(h or "").strip().lower()
        for key, pat in COLS.items():
            if key not in mapping and re.search(pat, h):
                mapping[key] = i
                break
    return mapping


def _num(v):
    if v is None or v == "":
        return None
    m = re.search(r"\d+(\.\d+)?", str(v))
    return float(m.group(0)) if m else None


def load_sheet(path: Path):
    data = files.read(path)
    ext = path.suffix.lower()
    if ext == ".csv":
        rows = list(csv.reader(io.StringIO(data.decode("utf8", "ignore"), newline="")))
    else:
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        rows = [list(r) for r in wb.active.iter_rows(values_only=True)]
    if not rows:
        return []
    mapping = _map_headers(rows[0])
    out = []
    for r in rows[1:]:
        if not any(c not in (None, "") for c in r):
            continue
        get = lambda k: (str(r[mapping[k]]).strip() if k in mapping and mapping[k] < len(r) and r[mapping[k]] is not None else "")
        out.append({
            "name": get("name") or "Unnamed",
            "email": get("email").lower(),
            "phone": re.sub(r"\D", "", get("phone"))[-10:],
            "branch": get("branch"),
            "cgpa": _num(get("cgpa")),
            "be_percent": _num(get("be_percent")),
            "resume_link": get("resume"),
            "source_file": path.name,
        })
    return out


def dedupe(cands):
    seen, out = set(), []
    for c in cands:
        key = c.get("email") or c.get("phone") or c.get("name", "").lower()
        if key and key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out
