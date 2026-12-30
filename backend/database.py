"""Database setup. SQLite on your laptop, PostgreSQL when DATABASE_URL is set."""
import os
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./interviews.db")
    # Hosting services give "postgres://..." but SQLAlchemy needs the driver name.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


URL = database_url()
engine = create_engine(
    URL,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False} if URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


class Interview(Base):
    __tablename__ = "interviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)  # which browser owns it
    role: Mapped[str] = mapped_column(String(80))
    level: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(20))
    total_questions: Mapped[int]
    report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    turns: Mapped[list["Turn"]] = relationship(
        order_by="Turn.id", cascade="all, delete-orphan"
    )
    profile: Mapped["InterviewProfile | None"] = relationship(cascade="all, delete-orphan")


class Turn(Base):
    """One question and the candidate's answer to it."""

    __tablename__ = "turns"

    id: Mapped[int] = mapped_column(primary_key=True)
    interview_id: Mapped[int] = mapped_column(ForeignKey("interviews.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)


class InterviewProfile(Base):
    """Extra details, in a new table so existing databases need no migration."""

    __tablename__ = "interview_profiles"

    interview_id: Mapped[int] = mapped_column(ForeignKey("interviews.id"), primary_key=True)
    candidate_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    used_resume: Mapped[bool] = mapped_column(default=False)
    # Cleared as soon as the interview is finished.
    resume_text: Mapped[str | None] = mapped_column(Text, nullable=True)


def get_db():
    with SessionLocal() as session:
        yield session
