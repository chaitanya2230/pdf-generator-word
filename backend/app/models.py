from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class TemplateOut(BaseModel):
    id: str
    name: str
    description: str
    kind: str  # docx | pdf
    is_harvik_master: bool = False
    placeholders: list[str]
    page_count: int = 0
    file_size: int = 0
    created_at: str
    preview_available: bool = True


class GenerateRequest(BaseModel):
    template_id: str
    records: list[dict[str, str]] = Field(min_length=1)
    mode: str = "single"  # single | manual_multi | bulk_csv
    filename_prefix: str = "Internship_Offer"


class DocumentOut(BaseModel):
    id: str
    job_id: str
    template_id: str
    candidate_name: str
    offer_reference: str
    filename_base: str
    status: str
    error_message: Optional[str] = None
    page_count: int = 0
    has_pdf: bool = False
    has_docx: bool = False
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class JobOut(BaseModel):
    id: str
    template_id: str
    template_name: str
    mode: str
    status: str
    total_count: int
    success_count: int
    failed_count: int
    has_zip_pdf: bool = False
    has_zip_docx: bool = False
    error_message: Optional[str] = None
    created_at: str
    completed_at: Optional[str] = None


class PreviewRequest(BaseModel):
    template_id: str
    record: dict[str, str]


class SettingsUpdate(BaseModel):
    converter_mode: Optional[str] = None
    max_bulk_records: Optional[int] = Field(default=None, ge=1, le=5000)
    worker_concurrency: Optional[int] = Field(default=None, ge=1, le=8)
    ai_provider: Optional[str] = None
    ai_model: Optional[str] = None
    ai_api_key: Optional[str] = None


class AIMappingRequest(BaseModel):
    columns: list[str]
    placeholders: list[str]
    sample_rows: list[dict[str, Any]] = Field(default_factory=list)
