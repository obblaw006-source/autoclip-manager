from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ProcessSettings(BaseModel):
    clip_seconds: float = Field(90, ge=5, le=90)
    mode: Literal["exact", "balanced"] = "exact"
    format: Literal["original", "9:16", "1:1"] = "original"
    fit: Literal["crop", "blur"] = "blur"
    resolution: int | None = None
    watermark_text: str = Field("", max_length=80)
    watermark_image: bool = False
    watermark_position: Literal["top-left", "top-right", "bottom-left", "bottom-right"] = "bottom-right"
    watermark_opacity: float = Field(0.7, ge=0.1, le=1)
    name_pattern: str = Field("{projet} - Partie {n}", min_length=1, max_length=120)


class FolderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    source_url: str | None = None

    @field_validator("name")
    @classmethod
    def strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Le nom est obligatoire.")
        return v


class FolderUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None


class ClipOut(BaseModel):
    id: int
    folder_id: int
    position: int
    name: str
    description: str
    origin_folder_id: int | None
    origin_index: int
    start_ms: int
    end_ms: int
    duration_ms: int
    frames: int
    size_bytes: int
    width: int
    height: int
    publish_status: str
    video_url: str
    thumb_url: str | None


class FolderSummary(BaseModel):
    id: int
    number: int
    name: str
    description: str
    status: str
    progress: float
    error: str | None
    source_type: str
    source_url: str | None
    source_filename: str | None
    clip_count: int
    total_duration_ms: int
    published_count: int
    cover_url: str | None
    created_at: datetime
    updated_at: datetime


class FolderDetail(FolderSummary):
    settings: dict
    source_meta: dict | None
    qc_report: dict | None
    available_resolutions: list[int]
    clips: list[ClipOut]


class ClipUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2200)
