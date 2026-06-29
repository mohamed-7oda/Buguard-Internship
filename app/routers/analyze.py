from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas import (
    NLQueryRequest, NLQueryResponse,
    RiskScoreRequest, RiskScoreResponse,
    EnrichRequest, EnrichResponse,
    ReportRequest, ReportResponse,
)
from app.ai import chains

router = APIRouter(prefix="/analyze", tags=["analysis"])


@router.post("/query", response_model=NLQueryResponse)
def natural_language_query(req: NLQueryRequest, db: Session = Depends(get_db)):
    """Translate a plain-English question into a structured asset query."""
    if not req.query or not req.query.strip():
        raise HTTPException(status_code=400, detail="Query must not be empty")
    return chains.nl_query(db, req.query.strip())


@router.post("/risk", response_model=RiskScoreResponse)
def risk_score(req: RiskScoreRequest, db: Session = Depends(get_db)):
    """Produce a risk assessment for a set of assets or a filtered group."""
    return chains.risk_score(db, asset_ids=req.asset_ids, filters=req.filters)


@router.post("/enrich", response_model=EnrichResponse)
def enrich(req: EnrichRequest, db: Session = Depends(get_db)):
    """Classify and enrich a single asset with environment/category/criticality."""
    try:
        return chains.enrich_asset(db, req.asset_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/report", response_model=ReportResponse)
def report(req: ReportRequest, db: Session = Depends(get_db)):
    """Generate a markdown security inventory report over the dataset."""
    return chains.generate_report(db, filters=req.filters)
