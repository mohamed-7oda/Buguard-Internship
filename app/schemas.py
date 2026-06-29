from __future__ import annotations
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, field_validator
from app.models import AssetType, AssetStatus


# ── Asset schemas ────────────────────────────────────────────────────────────

class AssetBase(BaseModel):
    type: AssetType
    value: str
    status: AssetStatus = AssetStatus.active
    source: str = "import"
    tags: list[str] = []
    metadata: dict[str, Any] = {}


class AssetCreate(AssetBase):
    id: Optional[str] = None
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None


class AssetUpdate(BaseModel):
    status: Optional[AssetStatus] = None
    tags: Optional[list[str]] = None
    metadata: Optional[dict[str, Any]] = None
    source: Optional[str] = None


class AssetOut(AssetBase):
    id: str
    first_seen: datetime
    last_seen: datetime

    model_config = {"from_attributes": True}

    @classmethod
    def from_orm_asset(cls, asset) -> "AssetOut":
        return cls(
            id=asset.id,
            type=asset.type,
            value=asset.value,
            status=asset.status,
            first_seen=asset.first_seen,
            last_seen=asset.last_seen,
            source=asset.source,
            tags=asset.tags or [],
            metadata=asset.metadata_ or {},
        )


class AssetWithRelationships(AssetOut):
    related: list["RelationshipOut"] = []


# ── Relationship schemas ─────────────────────────────────────────────────────

class RelationshipCreate(BaseModel):
    source_id: str
    target_id: str
    relation_type: str


class RelationshipOut(BaseModel):
    id: str
    source_id: str
    target_id: str
    relation_type: str
    created_at: datetime
    related_asset: Optional[AssetOut] = None

    model_config = {"from_attributes": True}


# ── Bulk import ──────────────────────────────────────────────────────────────

class BulkImportRecord(BaseModel):
    id: Optional[str] = None
    type: AssetType
    value: str
    status: AssetStatus = AssetStatus.active
    source: str = "import"
    tags: list[str] = []
    metadata: dict[str, Any] = {}
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None
    # relationship hints from the sample data format
    parent: Optional[str] = None
    covers: Optional[str] = None
    resolves_to: Optional[str] = None

    @field_validator("value")
    @classmethod
    def value_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("value must not be empty")
        return v.strip()


class BulkImportRequest(BaseModel):
    assets: list[Any]


class BulkImportResult(BaseModel):
    created: int
    updated: int
    skipped: int
    errors: list[dict[str, Any]]


# ── Pagination ───────────────────────────────────────────────────────────────

class PaginatedAssets(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[AssetOut]


# ── Analysis schemas ─────────────────────────────────────────────────────────

class NLQueryRequest(BaseModel):
    query: str


class NLQueryResponse(BaseModel):
    query: str
    interpreted_filters: dict[str, Any]
    results: list[AssetOut]
    count: int


class RiskScoreRequest(BaseModel):
    asset_ids: Optional[list[str]] = None
    filters: Optional[dict[str, Any]] = None


class RiskScoreResponse(BaseModel):
    overall_risk: str
    score: int
    summary: str
    findings: list[dict[str, Any]]
    assets_analyzed: int


class EnrichRequest(BaseModel):
    asset_id: str


class EnrichResponse(BaseModel):
    asset_id: str
    environment: str
    category: str
    criticality: str
    enriched_metadata: dict[str, Any]
    reasoning: str


class ReportRequest(BaseModel):
    filters: Optional[dict[str, Any]] = None
    format: str = "markdown"


class ReportResponse(BaseModel):
    report: str
    assets_covered: int
