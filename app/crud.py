from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, func
from app.models import Asset, AssetRelationship, AssetStatus, now_utc
from app.schemas import AssetCreate, AssetUpdate, BulkImportRecord, BulkImportResult, RelationshipCreate
import uuid


# ── Helpers ──────────────────────────────────────────────────────────────────

def _merge_tags(existing: list, incoming: list) -> list:
    return list(dict.fromkeys(existing + incoming))


def _merge_metadata(existing: dict, incoming: dict) -> dict:
    merged = dict(existing)
    merged.update(incoming)
    return merged


# ── Asset CRUD ───────────────────────────────────────────────────────────────

def get_asset(db: Session, asset_id: str) -> Optional[Asset]:
    return db.query(Asset).filter(Asset.id == asset_id).first()


def get_assets(
    db: Session,
    type: Optional[str] = None,
    status: Optional[str] = None,
    tag: Optional[str] = None,
    value_contains: Optional[str] = None,
    sort_by: str = "last_seen",
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 20,
):
    q = db.query(Asset)

    if type:
        q = q.filter(Asset.type == type)
    if status:
        q = q.filter(Asset.status == status)
    if value_contains:
        q = q.filter(Asset.value.ilike(f"%{value_contains}%"))
    if tag:
        q = q.filter(Asset.tags.contains([tag]))

    sort_col = getattr(Asset, sort_by, Asset.last_seen)
    if sort_dir == "asc":
        q = q.order_by(sort_col.asc())
    else:
        q = q.order_by(sort_col.desc())

    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()
    return total, items


def create_asset(db: Session, data: AssetCreate) -> Asset:
    now = now_utc()
    asset = Asset(
        id=data.id or str(uuid.uuid4()),
        type=data.type,
        value=data.value,
        status=data.status,
        source=data.source,
        tags=data.tags,
        metadata_=data.metadata,
        first_seen=data.first_seen or now,
        last_seen=data.last_seen or now,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


def update_asset(db: Session, asset: Asset, data: AssetUpdate) -> Asset:
    if data.status is not None:
        asset.status = data.status
    if data.tags is not None:
        asset.tags = _merge_tags(asset.tags or [], data.tags)
    if data.metadata is not None:
        asset.metadata_ = _merge_metadata(asset.metadata_ or {}, data.metadata)
    if data.source is not None:
        asset.source = data.source
    asset.last_seen = now_utc()
    db.commit()
    db.refresh(asset)
    return asset


def delete_asset(db: Session, asset: Asset) -> None:
    db.delete(asset)
    db.commit()


def mark_stale(db: Session, asset: Asset) -> Asset:
    asset.status = AssetStatus.stale
    db.commit()
    db.refresh(asset)
    return asset


# ── Bulk import ───────────────────────────────────────────────────────────────

def bulk_import(db: Session, records: list[BulkImportRecord]) -> BulkImportResult:
    created = updated = skipped = 0
    errors: list[dict] = []
    pending_rels: list[tuple[str, str, str]] = []  # (source_id, target_id, rel_type)

    for rec in records:
        try:
            existing = (
                db.query(Asset)
                .filter(Asset.type == rec.type, Asset.value == rec.value)
                .first()
            )
            now = now_utc()

            if existing:
                # Re-sighting: update last_seen, merge tags/metadata, reactivate if stale
                existing.last_seen = now
                existing.tags = _merge_tags(existing.tags or [], rec.tags)
                existing.metadata_ = _merge_metadata(existing.metadata_ or {}, rec.metadata)
                if existing.status == AssetStatus.stale:
                    existing.status = AssetStatus.active
                asset_id = existing.id
                updated += 1
            else:
                asset_id = rec.id or str(uuid.uuid4())
                asset = Asset(
                    id=asset_id,
                    type=rec.type,
                    value=rec.value,
                    status=rec.status,
                    source=rec.source,
                    tags=rec.tags,
                    metadata_=rec.metadata,
                    first_seen=rec.first_seen or now,
                    last_seen=rec.last_seen or now,
                )
                db.add(asset)
                created += 1

            # Queue relationship hints for second pass
            if rec.parent:
                pending_rels.append((asset_id, rec.parent, "subdomain_of"))
            if rec.covers:
                pending_rels.append((asset_id, rec.covers, "covers"))
            if rec.resolves_to:
                pending_rels.append((asset_id, rec.resolves_to, "resolves_to"))

        except Exception as exc:
            errors.append({"value": getattr(rec, "value", "?"), "error": str(exc)})
            skipped += 1
            db.rollback()

    db.commit()

    # Second pass: create relationships (ignore if either side is missing)
    for src, tgt, rtype in pending_rels:
        try:
            _upsert_relationship(db, src, tgt, rtype)
        except Exception:
            pass

    return BulkImportResult(created=created, updated=updated, skipped=skipped, errors=errors)


# ── Relationships ─────────────────────────────────────────────────────────────

def _upsert_relationship(db: Session, source_id: str, target_id: str, relation_type: str):
    existing = (
        db.query(AssetRelationship)
        .filter_by(source_id=source_id, target_id=target_id, relation_type=relation_type)
        .first()
    )
    if existing:
        return existing
    rel = AssetRelationship(
        id=str(uuid.uuid4()),
        source_id=source_id,
        target_id=target_id,
        relation_type=relation_type,
    )
    db.add(rel)
    db.commit()
    db.refresh(rel)
    return rel


def create_relationship(db: Session, data: RelationshipCreate) -> AssetRelationship:
    return _upsert_relationship(db, data.source_id, data.target_id, data.relation_type)


def get_asset_graph(db: Session, asset_id: str):
    rels_from = (
        db.query(AssetRelationship)
        .filter(AssetRelationship.source_id == asset_id)
        .all()
    )
    rels_to = (
        db.query(AssetRelationship)
        .filter(AssetRelationship.target_id == asset_id)
        .all()
    )
    return rels_from + rels_to


def get_all_assets_for_analysis(db: Session, filters: Optional[dict] = None) -> list[Asset]:
    q = db.query(Asset)
    if filters:
        if filters.get("type"):
            q = q.filter(Asset.type == filters["type"])
        if filters.get("status"):
            q = q.filter(Asset.status == filters["status"])
        if filters.get("tag"):
            q = q.filter(Asset.tags.contains([filters["tag"]]))
    return q.limit(500).all()
