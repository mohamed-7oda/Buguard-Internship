from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import Optional
from app.database import get_db
from app.auth import require_api_key
from app.models import Asset
from app import crud, schemas

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get("", response_model=schemas.PaginatedAssets)
def list_assets(
    type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    tag: Optional[str] = Query(None),
    value_contains: Optional[str] = Query(None),
    sort_by: str = Query("last_seen", pattern="^(last_seen|first_seen|value|type|status)$"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
):
    total, items = crud.get_assets(
        db, type=type, status=status, tag=tag,
        value_contains=value_contains, sort_by=sort_by,
        sort_dir=sort_dir, page=page, page_size=page_size,
    )
    return schemas.PaginatedAssets(
        total=total,
        page=page,
        page_size=page_size,
        items=[schemas.AssetOut.from_orm_asset(a) for a in items],
    )


@router.get("/{asset_id}", response_model=schemas.AssetWithRelationships)
def get_asset(asset_id: str, db: Session = Depends(get_db)):
    asset = crud.get_asset(db, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    rels = crud.get_asset_graph(db, asset_id)
    rel_outs = []
    for r in rels:
        related = r.target_asset if r.source_id == asset_id else r.source_asset
        rel_outs.append(schemas.RelationshipOut(
            id=r.id,
            source_id=r.source_id,
            target_id=r.target_id,
            relation_type=r.relation_type,
            created_at=r.created_at,
            related_asset=schemas.AssetOut.from_orm_asset(related) if related else None,
        ))

    out = schemas.AssetOut.from_orm_asset(asset)
    return schemas.AssetWithRelationships(**out.model_dump(), related=rel_outs)


@router.post("", response_model=schemas.AssetOut, status_code=201, dependencies=[Depends(require_api_key)])
def create_asset(data: schemas.AssetCreate, db: Session = Depends(get_db)):
    existing = db.query(Asset).filter_by(type=data.type, value=data.value).first()
    if existing:
        raise HTTPException(status_code=409, detail="Asset with this type+value already exists")
    asset = crud.create_asset(db, data)
    return schemas.AssetOut.from_orm_asset(asset)


@router.patch("/{asset_id}", response_model=schemas.AssetOut, dependencies=[Depends(require_api_key)])
def update_asset(asset_id: str, data: schemas.AssetUpdate, db: Session = Depends(get_db)):
    asset = crud.get_asset(db, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    updated = crud.update_asset(db, asset, data)
    return schemas.AssetOut.from_orm_asset(updated)


@router.delete("/{asset_id}", status_code=204, dependencies=[Depends(require_api_key)])
def delete_asset(asset_id: str, db: Session = Depends(get_db)):
    asset = crud.get_asset(db, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    crud.delete_asset(db, asset)


@router.post("/{asset_id}/stale", response_model=schemas.AssetOut, dependencies=[Depends(require_api_key)])
def mark_stale(asset_id: str, db: Session = Depends(get_db)):
    asset = crud.get_asset(db, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    return schemas.AssetOut.from_orm_asset(crud.mark_stale(db, asset))


# ── Relationships ─────────────────────────────────────────────────────────────

@router.post("/relationships", response_model=schemas.RelationshipOut, status_code=201,
             dependencies=[Depends(require_api_key)])
def create_relationship(data: schemas.RelationshipCreate, db: Session = Depends(get_db)):
    for aid in [data.source_id, data.target_id]:
        if not db.query(Asset).filter_by(id=aid).first():
            raise HTTPException(status_code=404, detail=f"Asset {aid} not found")
    rel = crud.create_relationship(db, data)
    return schemas.RelationshipOut(
        id=rel.id,
        source_id=rel.source_id,
        target_id=rel.target_id,
        relation_type=rel.relation_type,
        created_at=rel.created_at,
    )


@router.post("/import", response_model=schemas.BulkImportResult, status_code=200,
             dependencies=[Depends(require_api_key)])
def bulk_import(payload: schemas.BulkImportRequest, db: Session = Depends(get_db)):
    records: list[schemas.BulkImportRecord] = []
    parse_errors = []

    for i, raw in enumerate(payload.assets):
        try:
            records.append(schemas.BulkImportRecord.model_validate(raw))
        except Exception as exc:
            parse_errors.append({"index": i, "error": str(exc), "raw": str(raw)[:200]})

    result = crud.bulk_import(db, records)
    result.errors = parse_errors + result.errors
    result.skipped += len(parse_errors)
    return result
