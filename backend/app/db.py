from datetime import datetime, timezone

from sqlalchemy import (JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint, create_engine, text)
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
    publishing_paused: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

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
    hashtags: Mapped[str] = mapped_column(String(500), default="", server_default="")
    interest: Mapped[float | None] = mapped_column(Float)  # note d'intérêt 0..100 (découpage intelligent)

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

    # Résumé de la dernière publication : none | scheduled | publishing | processing | published | inbox | failed
    publish_status: Mapped[str] = mapped_column(String(20), default="none")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    folder: Mapped[Folder] = relationship(back_populates="clips")

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms


class AppSetting(Base):
    """Réglages modifiables depuis la page Paramètres (clé → valeur JSON)."""
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON)


class TikTokAccount(Base):
    """Compte TikTok connecté. Les jetons sont CHIFFRÉS et ne sortent jamais du serveur."""
    __tablename__ = "tiktok_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    open_id: Mapped[str] = mapped_column(String(200), unique=True)
    display_name: Mapped[str] = mapped_column(String(200), default="")
    username: Mapped[str] = mapped_column(String(200), default="")
    avatar_url: Mapped[str] = mapped_column(Text, default="")
    scopes: Mapped[str] = mapped_column(Text, default="")
    access_token_enc: Mapped[str] = mapped_column(Text)
    refresh_token_enc: Mapped[str] = mapped_column(Text)
    access_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    refresh_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    creator_info: Mapped[dict | None] = mapped_column(JSON)
    creator_info_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


# Statuts d'une publication
#   scheduled  : programmée (ou « maintenant », en attente du planificateur)
#   publishing : envoi en cours vers TikTok
#   processing : vidéo reçue par TikTok, traitement en cours chez eux
#   published  : publiée (mode direct)
#   inbox      : envoyée dans les brouillons TikTok (à finaliser dans l'appli)
#   failed     : échec (le message explique pourquoi)
#   canceled   : annulée
ACTIVE_PUB_STATUSES = ("scheduled", "publishing", "processing", "published", "inbox")


class Publication(Base):
    __tablename__ = "publications"
    __table_args__ = (
        # PROTECTION ANTI-DOUBLON : un clip ne peut avoir qu'une seule publication active ou réussie.
        Index("uq_publication_active_clip", "clip_id", unique=True,
              postgresql_where=text("status IN ('scheduled','publishing','processing','published','inbox')")),
        Index("ix_publication_due", "status", "scheduled_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clip_id: Mapped[int] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("tiktok_accounts.id", ondelete="SET NULL"))
    mode: Mapped[str] = mapped_column(String(10), default="direct")  # direct | inbox
    caption: Mapped[str] = mapped_column(Text, default="")
    privacy_level: Mapped[str | None] = mapped_column(String(40))
    disable_comment: Mapped[bool] = mapped_column(Boolean, default=False)
    disable_duet: Mapped[bool] = mapped_column(Boolean, default=False)
    disable_stitch: Mapped[bool] = mapped_column(Boolean, default=False)
    brand_content_toggle: Mapped[bool] = mapped_column(Boolean, default=False)
    brand_organic_toggle: Mapped[bool] = mapped_column(Boolean, default=False)
    is_aigc: Mapped[bool] = mapped_column(Boolean, default=False)

    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    publish_id: Mapped[str | None] = mapped_column(String(200))
    post_id: Mapped[str | None] = mapped_column(String(200))
    error: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(100))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    clip: Mapped[Clip] = relationship()
    account: Mapped[TikTokAccount | None] = relationship()
    logs: Mapped[list["PublicationLog"]] = relationship(order_by="PublicationLog.id", cascade="all, delete-orphan")


class PublicationLog(Base):
    """Journal de chaque étape d'une publication (visible dans l'interface)."""
    __tablename__ = "publication_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    publication_id: Mapped[int] = mapped_column(ForeignKey("publications.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    level: Mapped[str] = mapped_column(String(10), default="info")  # info | warn | error
    message: Mapped[str] = mapped_column(Text)
