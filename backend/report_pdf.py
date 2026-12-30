"""Build the downloadable PDF report."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fpdf import FPDF

FONTS = Path(__file__).parent / "fonts"
ACCENT = (67, 56, 202)


class Report(FPDF):
    def footer(self):
        self.set_y(-12)
        self.set_font("body", size=8)
        self.set_text_color(110)
        self.cell(0, 6, f"AI practice feedback, not a hiring decision. Page {self.page_no()}", align="C")

    def text_block(self, text, size=10, bold=False, color=(30, 30, 45), gap=1):
        self.set_font("body", "B" if bold else "", size)
        self.set_text_color(*color)
        self.multi_cell(0, size * 0.55, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(gap)

    def heading(self, text):
        if self.will_page_break(25):
            self.add_page()
        self.ln(3)
        self.text_block(text, 13, True, ACCENT, 2)


def build_pdf(interview, name: str | None, offset_minutes: int) -> bytes:
    report = interview.report
    created = interview.created_at
    if created.tzinfo is None:  # SQLite forgets the time zone; we store UTC
        created = created.replace(tzinfo=timezone.utc)
    local = created.astimezone(timezone(timedelta(minutes=offset_minutes)))

    pdf = Report()
    pdf.add_font("body", "", FONTS / "DejaVuSans.ttf")
    pdf.add_font("body", "B", FONTS / "DejaVuSans-Bold.ttf")
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_page()

    pdf.text_block("Interview Performance Report", 20, True, ACCENT, 3)
    pdf.text_block(f"Candidate: {name or 'Not provided'}", 11)
    pdf.text_block(f"Date: {local:%d %B %Y, %I:%M %p}", 11)
    pdf.text_block(f"Role: {interview.role} ({interview.level}, {interview.kind})", 11)

    pdf.heading("Scores")
    if report.get("overall") is None:
        pdf.text_block("Not scored (demo mode).")
    else:
        rows = [("Overall", report["overall"]), *((k.title(), v) for k, v in report["scores"].items())]
        for label, score in rows:
            pdf.set_font("body", "", 10)
            pdf.set_text_color(30, 30, 45)
            pdf.cell(40, 7, label)
            y = pdf.get_y()
            pdf.set_fill_color(228, 228, 240)
            pdf.rect(52, y + 2, 100, 3, style="F")
            if score > 0:
                pdf.set_fill_color(*ACCENT)
                pdf.rect(52, y + 2, score * 10, 3, style="F")
            pdf.set_x(156)
            pdf.cell(0, 7, f"{score}/10", new_x="LMARGIN", new_y="NEXT")

    pdf.heading("Summary")
    pdf.text_block(report.get("summary") or "None.")
    for title, key in (("Strengths", "strengths"), ("Improvement suggestions", "improvements")):
        pdf.heading(title)
        for item in report.get(key) or ["None recorded."]:
            pdf.text_block(f"• {item}")

    pdf.heading("Complete transcript")
    for number, turn in enumerate(interview.turns, 1):
        pdf.text_block(f"Q{number}. {turn.question}", bold=True)
        pdf.text_block(turn.answer or "(no answer)", gap=4)
    return bytes(pdf.output())
