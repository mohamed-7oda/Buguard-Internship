import json
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.ai.llm import get_llm
from app.ai.prompts import NL_QUERY_PROMPT, RISK_SCORE_PROMPT, ENRICH_PROMPT, REPORT_PROMPT
from app import crud
from app.schemas import (
    AssetOut, NLQueryResponse, RiskScoreResponse, EnrichResponse, ReportResponse
)


def _extract_json(text: str) -> dict:
    """Extract the first JSON object from an LLM response string."""
    text = text.strip()
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        raise ValueError(f"No JSON found in LLM response: {text[:200]}")
    return json.loads(match.group())


def _asset_to_dict(asset) -> dict:
    return {
        "id": asset.id,
        "type": asset.type.value if hasattr(asset.type, "value") else asset.type,
        "value": asset.value,
        "status": asset.status.value if hasattr(asset.status, "value") else asset.status,
        "first_seen": asset.first_seen.isoformat() if asset.first_seen else None,
        "last_seen": asset.last_seen.isoformat() if asset.last_seen else None,
        "source": asset.source,
        "tags": asset.tags or [],
        "metadata": asset.metadata_ or {},
    }


# ── Feature 1: Natural-language asset query ───────────────────────────────────

def nl_query(db: Session, query: str) -> NLQueryResponse:
    llm = get_llm()
    chain = NL_QUERY_PROMPT | llm

    try:
        result = chain.invoke({"query": query})
        parsed = _extract_json(result.content)
    except Exception as exc:
        return NLQueryResponse(
            query=query,
            interpreted_filters={"error": str(exc)},
            results=[],
            count=0,
        )

    filters = {
        "type": parsed.get("type"),
        "status": parsed.get("status"),
        "tag": parsed.get("tag"),
        "value_contains": parsed.get("value_contains"),
    }

    _, assets = crud.get_assets(
        db,
        type=filters["type"],
        status=filters["status"],
        tag=filters["tag"],
        value_contains=filters["value_contains"],
        page=1,
        page_size=100,
    )

    return NLQueryResponse(
        query=query,
        interpreted_filters={**filters, "explanation": parsed.get("explanation", "")},
        results=[AssetOut.from_orm_asset(a) for a in assets],
        count=len(assets),
    )


# ── Feature 2: Risk scoring & summarization ───────────────────────────────────

def risk_score(db: Session, asset_ids: Optional[list[str]] = None,
               filters: Optional[dict] = None) -> RiskScoreResponse:
    if asset_ids:
        assets = [crud.get_asset(db, aid) for aid in asset_ids if crud.get_asset(db, aid)]
    else:
        assets = crud.get_all_assets_for_analysis(db, filters)

    if not assets:
        return RiskScoreResponse(
            overall_risk="low",
            score=0,
            summary="No assets found for analysis.",
            findings=[],
            assets_analyzed=0,
        )

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    soon = now + timedelta(days=30)

    # Pre-annotate certs with expiry info before sending to LLM
    asset_dicts = []
    for a in assets:
        d = _asset_to_dict(a)
        if a.type.value == "certificate":
            expires_str = (a.metadata_ or {}).get("expires")
            if expires_str:
                try:
                    exp = datetime.fromisoformat(expires_str.replace("Z", ""))
                    d["cert_expired"] = exp < now
                    d["cert_expiring_soon"] = now <= exp <= soon
                except ValueError:
                    pass
        asset_dicts.append(d)

    llm = get_llm()
    chain = RISK_SCORE_PROMPT | llm

    try:
        result = chain.invoke({"assets_json": json.dumps(asset_dicts, indent=2)})
        parsed = _extract_json(result.content)
    except Exception as exc:
        return RiskScoreResponse(
            overall_risk="unknown",
            score=0,
            summary=f"Analysis failed: {exc}",
            findings=[],
            assets_analyzed=len(assets),
        )

    return RiskScoreResponse(
        overall_risk=parsed.get("overall_risk", "unknown"),
        score=int(parsed.get("score", 0)),
        summary=parsed.get("summary", ""),
        findings=parsed.get("findings", []),
        assets_analyzed=len(assets),
    )


# ── Feature 3: Automated enrichment & categorization ─────────────────────────

def enrich_asset(db: Session, asset_id: str) -> EnrichResponse:
    asset = crud.get_asset(db, asset_id)
    if not asset:
        raise ValueError(f"Asset {asset_id} not found")

    llm = get_llm()
    chain = ENRICH_PROMPT | llm

    asset_dict = _asset_to_dict(asset)

    try:
        result = chain.invoke({"asset_json": json.dumps(asset_dict, indent=2)})
        parsed = _extract_json(result.content)
    except Exception as exc:
        raise RuntimeError(f"Enrichment failed: {exc}") from exc

    enriched_meta = parsed.get("enriched_metadata", {})
    # Persist enrichment back to the asset
    from app.schemas import AssetUpdate
    crud.update_asset(db, asset, AssetUpdate(metadata=enriched_meta))

    return EnrichResponse(
        asset_id=asset_id,
        environment=parsed.get("environment", "unknown"),
        category=parsed.get("category", "other"),
        criticality=parsed.get("criticality", "low"),
        enriched_metadata=enriched_meta,
        reasoning=parsed.get("reasoning", ""),
    )


# ── Feature 4: Natural-language report generation ─────────────────────────────

def generate_report(db: Session, filters: Optional[dict] = None) -> ReportResponse:
    assets = crud.get_all_assets_for_analysis(db, filters)

    if not assets:
        return ReportResponse(
            report="# DarkAtlas Security Report\n\nNo assets found matching the specified filters.",
            assets_covered=0,
        )

    llm = get_llm()
    chain = REPORT_PROMPT | llm

    asset_dicts = [_asset_to_dict(a) for a in assets]

    try:
        result = chain.invoke({
            "assets_json": json.dumps(asset_dicts, indent=2),
            "total": len(assets),
        })
        report_text = result.content
    except Exception as exc:
        report_text = f"# Report Generation Failed\n\nError: {exc}"

    return ReportResponse(report=report_text, assets_covered=len(assets))
