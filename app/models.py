import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Enum, DateTime, JSON, ForeignKey, Table, Index
)
from sqlalchemy.orm import relationship
from app.database import Base
import enum


class AssetType(str, enum.Enum):
    domain = "domain"
    subdomain = "subdomain"
    ip_address = "ip_address"
    service = "service"
    certificate = "certificate"
    technology = "technology"


class AssetStatus(str, enum.Enum):
    active = "active"
    stale = "stale"
    archived = "archived"


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Asset(Base):
    __tablename__ = "assets"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    type = Column(Enum(AssetType), nullable=False)
    value = Column(String, nullable=False)
    status = Column(Enum(AssetStatus), nullable=False, default=AssetStatus.active)
    first_seen = Column(DateTime, nullable=False, default=now_utc)
    last_seen = Column(DateTime, nullable=False, default=now_utc, onupdate=now_utc)
    source = Column(String, nullable=False, default="import")
    tags = Column(JSON, nullable=False, default=list)
    metadata_ = Column("metadata", JSON, nullable=False, default=dict)

    relationships_from = relationship(
        "AssetRelationship",
        foreign_keys="AssetRelationship.source_id",
        back_populates="source_asset",
        cascade="all, delete-orphan",
    )
    relationships_to = relationship(
        "AssetRelationship",
        foreign_keys="AssetRelationship.target_id",
        back_populates="target_asset",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_assets_type", "type"),
        Index("ix_assets_status", "status"),
        Index("ix_assets_value", "value"),
        Index("ix_assets_type_value", "type", "value", unique=True),
    )


class AssetRelationship(Base):
    __tablename__ = "asset_relationships"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    source_id = Column(String, ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    target_id = Column(String, ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    relation_type = Column(String, nullable=False)
    created_at = Column(DateTime, default=now_utc)

    source_asset = relationship("Asset", foreign_keys=[source_id], back_populates="relationships_from")
    target_asset = relationship("Asset", foreign_keys=[target_id], back_populates="relationships_to")

    __table_args__ = (
        Index("ix_rel_source", "source_id"),
        Index("ix_rel_target", "target_id"),
        Index("ix_rel_unique", "source_id", "target_id", "relation_type", unique=True),
    )
