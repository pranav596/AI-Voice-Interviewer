"""FastAPI app: the API plus the web page."""
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import ai, resume
from .database import Base, Interview, InterviewProfile, Turn, engine, get_db
from .report_pdf import build_pdf

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(_app):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Voice Interviewer", lifespan=lifespan)

# Simple limit so one visitor cannot easily use up your free AI quota.
_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if request.method == "POST":
        ip = request.client.host if request.client else "unknown"
        now, hits = time.monotonic(), _hits[ip]
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= int(os.getenv("RATE_LIMIT_PER_MINUTE", "20")):
            return JSONResponse({"detail": "Too many requests. Wait a minute."}, status_code=429)
        hits.append(now)
    return await call_next(request)


@app.exception_handler(ai.AIError)
async def ai_error(_request, error):
    return JSONResponse({"detail": str(error)}, status_code=502)


class NewInterview(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    role: str = Field(min_length=2, max_length=80)
    level: Literal["fresher", "junior", "senior"]
    kind: Literal["technical", "behavioural", "mixed"]
    total_questions: int = Field(ge=2, le=8)
    candidate_name: str | None = Field(default=None, max_length=80)
    resume_text: str | None = Field(default=None, max_length=resume.MAX_CHARS)


class Answer(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    turn_id: int
    answer: str = Field(min_length=1, max_length=4000)


def client_id(x_client_id: str = Header(min_length=16, max_length=64)) -> str:
    return x_client_id


def owned(interview_id: int, owner: str, db: Session) -> Interview:
    interview = db.get(Interview, interview_id)
    if interview is None or interview.client_id != owner:
        raise HTTPException(404, "Interview not found")
    return interview


def view(interview: Interview) -> dict:
    current = next((t for t in interview.turns if t.answer is None), None)
    created = interview.created_at
    if created.tzinfo is None:  # SQLite forgets the time zone; we store UTC
        created = created.replace(tzinfo=timezone.utc)
    profile = interview.profile
    return {
        "id": interview.id,
        "candidate_name": profile.candidate_name if profile else None,
        "used_resume": bool(profile and profile.used_resume),
        "role": interview.role,
        "level": interview.level,
        "kind": interview.kind,
        "total_questions": interview.total_questions,
        "created_at": created.isoformat(),
        "turns": [{"question": t.question, "answer": t.answer} for t in interview.turns],
        "current": {"turn_id": current.id, "question": current.question} if current else None,
        "report": interview.report,
    }


@app.get("/api/health")
def health():
    return {"status": "ok", "demo_mode": ai.demo_mode()}


@app.post("/api/interviews", status_code=201)
def start(body: NewInterview, owner: str = Depends(client_id), db: Session = Depends(get_db)):
    cv = resume.redact(body.resume_text) if body.resume_text else None
    first = ai.next_question(body.role, body.level, body.kind, [], cv)
    interview = Interview(
        client_id=owner,
        **body.model_dump(exclude={"candidate_name", "resume_text"}),
        turns=[Turn(question=first)],
        profile=InterviewProfile(
            candidate_name=body.candidate_name or None, used_resume=bool(cv) and not ai.demo_mode(), resume_text=cv
        ),
    )
    db.add(interview)
    db.commit()
    return view(interview)


@app.post("/api/interviews/{interview_id}/answers")
def answer(
    interview_id: int,
    body: Answer,
    owner: str = Depends(client_id),
    db: Session = Depends(get_db),
):
    interview = owned(interview_id, owner, db)
    turn = next((t for t in interview.turns if t.answer is None), None)
    if turn is None or turn.id != body.turn_id:
        raise HTTPException(409, "That question was already answered. Reload the page.")

    turn.answer = body.answer
    history = [(t.question, t.answer) for t in interview.turns]
    info = (interview.role, interview.level, interview.kind)
    # If the AI call fails nothing is committed, so the user can simply retry.
    if len(history) >= interview.total_questions:
        interview.report = ai.make_report(*info, history)
        if interview.profile:
            interview.profile.resume_text = None  # no longer needed
    else:
        cv = interview.profile.resume_text if interview.profile else None
        interview.turns.append(Turn(question=ai.next_question(*info, history, cv)))
    db.commit()
    return view(interview)


@app.get("/api/interviews")
def history(owner: str = Depends(client_id), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Interview)
        .where(Interview.client_id == owner)
        .order_by(Interview.id.desc())
        .limit(20)
    )
    return [
        {
            "id": r.id,
            "role": r.role,
            "created_at": r.created_at.isoformat(),
            "overall": r.report.get("overall") if r.report else None,
            "finished": r.report is not None,
        }
        for r in rows
    ]


@app.get("/api/interviews/{interview_id}")
def get_one(interview_id: int, owner: str = Depends(client_id), db: Session = Depends(get_db)):
    return view(owned(interview_id, owner, db))


@app.delete("/api/interviews/{interview_id}", status_code=204)
def delete(interview_id: int, owner: str = Depends(client_id), db: Session = Depends(get_db)):
    db.delete(owned(interview_id, owner, db))
    db.commit()


@app.post("/api/resume")
async def upload_resume(request: Request, _owner: str = Depends(client_id)):
    """The browser sends the PDF as the raw request body. Nothing is stored here."""
    if request.headers.get("content-type", "").split(";")[0] != "application/pdf":
        raise HTTPException(415, "Only PDF files are accepted.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > resume.MAX_BYTES:
            raise HTTPException(413, "The PDF must be 2 MB or smaller.")
    try:
        text = await run_in_threadpool(resume.extract_text, bytes(data))
    except resume.ResumeError as error:
        raise HTTPException(422, str(error)) from error
    return {"text": text}


@app.get("/api/progress")
def progress(owner: str = Depends(client_id), db: Session = Depends(get_db)):
    """Scores of the latest 50 scored interviews, oldest first."""
    rows = db.scalars(
        select(Interview)
        .where(Interview.client_id == owner)
        .order_by(Interview.id.desc())
    )
    points = []
    for row in rows:
        if not row.report or row.report.get("overall") is None:
            continue  # unfinished, or demo mode without scores
        data = view(row)
        points.append({
            "id": row.id,
            "role": row.role,
            "created_at": data["created_at"],
            "overall": row.report["overall"],
            **row.report["scores"],
        })
        if len(points) == 50:
            break
    return points[::-1]


@app.get("/api/interviews/{interview_id}/report.pdf")
def report_pdf(
    interview_id: int,
    offset_minutes: int = Query(0, ge=-720, le=840),
    owner: str = Depends(client_id),
    db: Session = Depends(get_db),
):
    interview = owned(interview_id, owner, db)
    if interview.report is None:
        raise HTTPException(409, "Finish the interview before downloading the report.")
    name = interview.profile.candidate_name if interview.profile else None
    return Response(
        build_pdf(interview, name, offset_minutes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="interview-report-{interview.id}.pdf"',
            "Cache-Control": "no-store",
        },
    )


# Keep this last: it serves index.html, style.css and app.js.
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
