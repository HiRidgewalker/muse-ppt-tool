from enum import Enum
from pydantic import BaseModel, Field, field_validator, model_validator


class LayoutType(str, Enum):
    COVER = "cover"
    AGENDA = "agenda"
    SECTION = "section"
    BULLETS = "bullets"
    TWO_COLUMN = "two_column"
    IMAGE_TEXT = "image_text"
    TABLE = "table"
    CHART = "chart"
    QUOTE = "quote"
    CLOSING = "closing"


class OutlineItem(BaseModel):
    index: int = Field(ge=1)
    layout: LayoutType
    title: str = Field(max_length=30)
    intent: str = Field(default="", max_length=100)
    source_chunk_ids: list[int] = Field(default_factory=list)


class Outline(BaseModel):
    items: list[OutlineItem]


class SlideContent(BaseModel):
    index: int = Field(ge=1)
    layout: LayoutType
    title: str = Field(max_length=30)
    bullets: list[str] = Field(default_factory=list, max_length=5)
    # two_column uses bullets as left and body split? body holds right column text
    body: str | None = Field(default=None, max_length=300)
    table: list[list[str]] | None = None
    chart_series: dict | None = None  # {"categories": [...], "values": [...], "name": str}
    image_prompt: str | None = None
    speaker_notes: str = Field(default="", max_length=200)

    @field_validator("bullets")
    @classmethod
    def _bullet_len(cls, v):
        for b in v:
            if len(b) > 40:
                raise ValueError("each bullet must be <= 40 chars")
        return v

    @model_validator(mode="after")
    def _layout_fields(self):
        if self.layout == LayoutType.TABLE and not self.table:
            raise ValueError("table layout requires table data")
        if self.layout == LayoutType.CHART and not self.chart_series:
            raise ValueError("chart layout requires chart_series")
        if self.layout not in (LayoutType.TABLE,) and self.table is not None:
            raise ValueError("table data only allowed for table layout")
        if self.layout not in (LayoutType.CHART,) and self.chart_series is not None:
            raise ValueError("chart_series only allowed for chart layout")
        return self


class CreateTaskRequest(BaseModel):
    page_count: int = Field(ge=3, le=30)
    style_id: str = "business"
    title: str = Field(min_length=1, max_length=200)
    topic: str | None = Field(default=None, max_length=200)
    material_text: str | None = None
    user_id: str | None = None

    @field_validator("style_id")
    @classmethod
    def _style_exists(cls, v):
        from app.styles import STYLES
        if v not in STYLES:
            raise ValueError(f"unknown style_id: {v}")
        return v


class TaskOut(BaseModel):
    id: str
    status: str
    current_step: str | None = None
    style_id: str
    page_count: int
    title: str
    file_key: str | None = None
    file_size: int | None = None
    checksum: str | None = None
    error_step: str | None = None
    error_msg: str | None = None
    retry_count: int = 0
    outline: list | None = None
    slides: list | None = None

    model_config = {"from_attributes": True}
