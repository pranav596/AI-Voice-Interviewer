"""Turn an uploaded PDF resume into plain text. The PDF itself is never saved."""
import io
import re

from pypdf import PdfReader

MAX_BYTES = 2 * 1024 * 1024
MAX_PAGES = 5
MAX_CHARS = 8000


class ResumeError(Exception):
    pass


def redact(text: str) -> str:
    """Hide emails, links and phone numbers. Names and addresses may remain."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]", text)
    text = re.sub(r"(?i)\b(?:https?://|www\.|linkedin\.com/|github\.com/)\S+", "[link]", text)
    return re.sub(
        r"\+?\(?\d[\d ()-]{8,}\d",
        lambda m: "[phone]" if sum(c.isdigit() for c in m[0]) >= 10 else m[0],
        text,
    )


def extract_text(data: bytes) -> str:
    if not data.startswith(b"%PDF-"):
        raise ResumeError("That file is not a PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ResumeError("Password-protected PDFs are not supported.")
        if len(reader.pages) > MAX_PAGES:
            raise ResumeError(f"Use a resume of {MAX_PAGES} pages or fewer.")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except ResumeError:
        raise
    except Exception as error:  # damaged files can raise many different errors
        raise ResumeError("Could not read that PDF. Try exporting it again.") from error
    text = re.sub(r"[^\S\n]+", " ", text.replace("\x00", "")).strip()
    if len(text) < 100:
        raise ResumeError("Too little text found. Scanned or image-only PDFs do not work.")
    return redact(text)[:MAX_CHARS]
