from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class ProcessSettings(BaseModel):
    # smart = découpage intelligent (silences / scènes), clips entre min_seconds et clip_seconds
    mode: Literal["smart", "exact", "balanced"] = "smart"
    clip_seconds: float = Field(90, ge=5, le=90)          # durée maximale
    min_seconds: float = Field(74, ge=1, le=90)           # durée minimale (mode smart)
    clip_count: int | None = Field(None, ge=1, le=1000)   # garder seulement les N meilleurs passages
    format: Literal["original", "9:16", "1:1"] = "9:16"
    fit: Literal["crop", "blur"] = "blur"
    resolution: int | None = None
    watermark_text: str = Field("", max_length=80)
    watermark_image: bool = False
    watermark_position: Literal["top-left", "top-right", "bottom-left", "bottom-right"] = "bottom-right"
    watermark_opacity: float = Field(0.7, ge=0.1, le=1)
    name_pattern: str = Field("CLIP {n}", min_length=1, max_length=120)

    @model_validator(mode="after")
    def check_durations(self):
        if self.mode == "smart" and self.min_seconds > self.clip_seconds:
            raise ValueError("La durée minimale doit être inférieure ou égale à la durée maximale.")
        return self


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
    publishing_paused: bool | None = None


class ClipOut(BaseModel):
    id: int
    folder_id: int
    position: int
    name: str
    description: str
    hashtags: str
    interest: float | None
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
    publishing_paused: bool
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
    hashtags: str | None = Field(None, max_length=500)
