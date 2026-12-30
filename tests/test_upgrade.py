import io

from fpdf import FPDF
from pypdf import PdfReader, PdfWriter

from test_api import ME, OTHER, SETUP, client, reply  # noqa: F401  (client is a fixture)

from backend import ai, resume
from backend.database import InterviewProfile, SessionLocal

PDF = {**ME, "Content-Type": "application/pdf"}
RESUME = (
    "Asha Patil. asha@example.com +91 98765 43210. Education 2023 - 2027. "
    "Built a library management system with FastAPI and PostgreSQL for 300 students."
)


def make_pdf(text, pages=1):
    pdf = FPDF()
    for _ in range(pages):
        pdf.add_page()
        pdf.set_font("helvetica", size=11)
        pdf.multi_cell(0, 6, text)
    return bytes(pdf.output())


def test_resume_is_extracted_and_redacted(client):
    response = client.post("/api/resume", content=make_pdf(RESUME), headers=PDF)
    assert response.status_code == 200
    text = response.json()["text"]
    assert "FastAPI" in text and "2023 - 2027" in text
    assert "asha@example.com" not in text and "98765" not in text


def test_bad_uploads_are_rejected(client):
    def status(content, headers=PDF):
        return client.post("/api/resume", content=content, headers=headers).status_code

    assert status(b"hello", {**ME, "Content-Type": "text/plain"}) == 415
    assert status(b"not really a pdf") == 422
    assert status(b"%PDF-1.7 broken") == 422
    assert status(b"%PDF-" + b"0" * resume.MAX_BYTES) == 413
    assert status(make_pdf("too short")) == 422
    assert status(make_pdf(RESUME, pages=6)) == 422
    writer = PdfWriter(clone_from=io.BytesIO(make_pdf(RESUME)))
    writer.encrypt("secret", algorithm="RC4-128")
    locked = io.BytesIO()
    writer.write(locked)
    assert status(locked.getvalue()) == 422


def test_resume_reaches_ai_then_is_erased(client, monkeypatch):
    prompts = []

    def fake(prompt):
        prompts.append(prompt)
        return {"question": f"Question {len(prompts)}?", "overall": 7,
                "scores": {"technical": 6, "communication": 8, "structure": 7},
                "summary": "Good.", "strengths": ["Clear"], "improvements": ["Add numbers"]}

    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setattr(ai, "_ask_model", fake)
    body = {**SETUP, "candidate_name": "Asha Patil", "resume_text": RESUME}
    data = client.post("/api/interviews", json=body, headers=ME).json()
    assert data["used_resume"] and "resume_text" not in data
    data = reply(client, data).json()
    assert all("library management" in p for p in prompts)
    assert not any("asha@example.com" in p for p in prompts)
    done = reply(client, data, "I designed the database. " * 100).json()
    with SessionLocal() as db:
        assert db.get(InterviewProfile, done["id"]).resume_text is None

    points = client.get("/api/progress", headers=ME).json()
    assert points[-1]["technical"] == 6 and points[-1]["overall"] == 7
    assert client.get("/api/progress", headers=OTHER).json() == []

    url = f"/api/interviews/{done['id']}/report.pdf?offset_minutes=330"
    assert client.get(url, headers=OTHER).status_code == 404
    response = client.get(url, headers=ME)
    assert response.headers["content-type"] == "application/pdf"
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(response.content)).pages)
    for expected in ("Asha Patil", "Technical", "Add numbers", "Question 2?", "I designed"):
        assert expected in text


def test_no_pdf_before_finish(client):
    data = client.post("/api/interviews", json=SETUP, headers=ME).json()
    assert client.get(f"/api/interviews/{data['id']}/report.pdf", headers=ME).status_code == 409
