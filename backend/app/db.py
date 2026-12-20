from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from app.config import get_settings

engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Folder(Base):
    """Un projet = une vidéo importée = un dossier de clips."""
    __tablename__ = "folders"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(Integer, unique=True)  # « DOSSIER 01 »
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    cover_path: Mapped[str | None] = mapped_column(String(500))

    source_type: Mapped[str] = mapped_column(String(20), default="upload")  # upload | youtube
    source_url: Mapped[str | None] = mapped_column(String(500))
    source_filename: Mapped[str | None] = mapped_column(String(300))
    source_path: Mapped[str | None] = mapped_column(String(500))
    source_meta: Mapped[dict | None] = mapped_column(JSON)

    # draft → uploaded → queued → processing → ready | qc_failed | error
    status: Mapped[str] = mapped_column(String(20), default="draft")
    progress: Mapped[float] = mapped_column(default=0.0)
    error: Mapped[str | None] = mapped_column(Text)
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    qc_report: Mapped[dict | None] = mapped_column(JSON)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    clips: Mapped[list["Clip"]] = relationship(back_populates="folder", order_by="Clip.position",
                                               cascade="all, delete-orphan")


class Clip(Base):
    __tablename__ = "clips"
    __table_args__ = (UniqueConstraint("folder_id", "position", name="uq_clip_folder_position",
                                       deferrable=True, initially="DEFERRED"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    folder_id: Mapped[int] = mapped_column(ForeignKey("folders.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)  # ordre dans le dossier (1, 2, 3…)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")

    # Origine : quel passage de quelle vidéo (reste vrai si le clip est déplacé)
    origin_folder_id: Mapped[int | None] = mapped_column(Integer)
    origin_index: Mapped[int] = mapped_column(Integer)
    start_ms: Mapped[int] = mapped_column(BigInteger)
    end_ms: Mapped[int] = mapped_column(BigInteger)
    frames: Mapped[int] = mapped_column(Integer)

    file_path: Mapped[str] = mapped_column(String(500))
    thumb_path: Mapped[str | None] = mapped_column(String(500))
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)

    # Étape 6 : none | scheduled | publishing | submitted | published | failed
    publish_status: Mapped[str] = mapped_column(String(20), default="none")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    folder: Mapped[Folder] = relationship(back_populates="clips")

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms
