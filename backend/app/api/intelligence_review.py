"""Intelligence classification & entity review API (Milestone 3 §22)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.enums import ReviewState
from app.models.intelligence.classification import ArticleClassification, ClassificationEvidence
from app.models.intelligence.entity import EntityAlias, IntelligenceEntity
from app.models.intelligence.mention import ArticleEntityMention
from app.models.intelligence.indicator import ArticleIndicatorObservation, Indicator
from app.models.intelligence.processing import ArticleProcessingRun
from app.models.intelligence.relationship import RelationshipObservation
from app.schemas.common import PaginatedResponse
from app.schemas.intelligence import (
    AliasCreate,
    EntityCreate,
    EntityResponse,
    EntityUpdate,
    LinkMentionAction,
    SetPrimaryAction,
)
from app.services.intelligence.entities import normalize_alias

router = APIRouter(tags=["intelligence"])


def _parse_uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid identifier") from exc


def _entity_dict(e: IntelligenceEntity) -> dict:
    return {
        "id": str(e.id), "entity_type": e.entity_type, "canonical_name": e.canonical_name,
        "normalized_name": e.normalized_name, "description": e.description,
        "verification_state": e.verification_state, "is_active": e.is_active,
        "created_at": e.created_at, "updated_at": e.updated_at,
    }


# --- Classifications -------------------------------------------------------
@router.get("/classifications")
async def list_classifications(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    category: str | None = None,
    review_state: str | None = None,
    article_id: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List classification results with filters (§22)."""
    q = select(ArticleClassification)
    cq = select(func.count()).select_from(ArticleClassification)
    if category:
        q = q.where(ArticleClassification.category == category)
        cq = cq.where(ArticleClassification.category == category)
    if review_state:
        q = q.where(ArticleClassification.review_state == review_state)
        cq = cq.where(ArticleClassification.review_state == review_state)
    if article_id:
        uid = _parse_uuid(article_id)
        q = q.where(ArticleClassification.article_id == uid)
        cq = cq.where(ArticleClassification.article_id == uid)

    total = (await db.execute(cq)).scalar_one()
    q = q.order_by(ArticleClassification.score.desc()).limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    items = [{
        "id": str(c.id), "article_id": str(c.article_id), "category": c.category,
        "is_primary": c.is_primary, "score": c.score, "confidence_band": c.confidence_band,
        "taxonomy_version": c.taxonomy_version, "rule_set_version": c.rule_set_version,
        "processing_revision": c.processing_revision, "review_state": c.review_state,
        "created_at": c.created_at, "updated_at": c.updated_at,
    } for c in rows]
    return PaginatedResponse[dict](items=items, total=total, limit=limit, offset=offset)


@router.get("/articles/{article_id}/classifications")
async def list_article_classifications(
    article_id: str,
    include_evidence: bool = Query(False),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List classifications for an article, optionally with evidence (§22)."""
    uid = _parse_uuid(article_id)
    q = select(ArticleClassification).where(
        ArticleClassification.article_id == uid
    ).order_by(ArticleClassification.score.desc())
    rows = (await db.execute(q)).scalars().all()
    items = []
    for c in rows:
        item = {
            "id": str(c.id), "category": c.category, "is_primary": c.is_primary,
            "score": c.score, "confidence_band": c.confidence_band,
            "rule_set_version": c.rule_set_version, "review_state": c.review_state,
            "created_at": c.created_at,
        }
        if include_evidence:
            ev_rows = (await db.execute(
                select(ClassificationEvidence).where(
                    ClassificationEvidence.classification_id == c.id
                )
            )).scalars().all()
            item["evidence"] = [{
                "rule_id": e.rule_id, "pattern_id": e.pattern_id,
                "article_field": e.article_field, "text_span": e.text_span,
                "weight_contribution": e.weight_contribution, "is_negative": e.is_negative,
            } for e in ev_rows]
        items.append(item)
    return PaginatedResponse[dict](items=items, total=len(items), limit=len(items), offset=0)


async def _get_classification(db: AsyncSession, cid: str) -> ArticleClassification:
    obj = await db.get(ArticleClassification, _parse_uuid(cid))
    if obj is None:
        raise HTTPException(status_code=404, detail="Classification not found")
    return obj


@router.post("/classifications/{classification_id}/confirm")
async def confirm_classification(classification_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Human-confirm a classification (§18). Preserves original machine evidence."""
    c = await _get_classification(db, classification_id)
    c.review_state = ReviewState.CONFIRMED
    await db.commit()
    return {"id": str(c.id), "review_state": c.review_state}


@router.post("/classifications/{classification_id}/reject")
async def reject_classification(classification_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Reject a classification (§18)."""
    c = await _get_classification(db, classification_id)
    c.review_state = ReviewState.REJECTED
    await db.commit()
    return {"id": str(c.id), "review_state": c.review_state}


@router.post("/classifications/{classification_id}/set-primary")
async def set_primary(classification_id: str, body: SetPrimaryAction,
                      db: AsyncSession = Depends(get_db)) -> dict:
    """Set the primary category for an article (at most one primary, §8)."""
    c = await _get_classification(db, classification_id)
    existing = (await db.execute(
        select(ArticleClassification).where(
            ArticleClassification.article_id == c.article_id,
            ArticleClassification.is_primary.is_(True),
        )
    )).scalars().all()
    for other in existing:
        other.is_primary = False
    c.is_primary = True
    c.category = body.category
    c.review_state = ReviewState.CONFIRMED
    await db.commit()
    return {"id": str(c.id), "category": c.category, "is_primary": True}


# --- Processing runs -------------------------------------------------------
@router.get("/processing-runs")
async def list_processing_runs(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    article_id: str | None = None,
    state: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List article processing runs (§22)."""
    q = select(ArticleProcessingRun)
    cq = select(func.count()).select_from(ArticleProcessingRun)
    if article_id:
        uid = _parse_uuid(article_id)
        q = q.where(ArticleProcessingRun.article_id == uid)
        cq = cq.where(ArticleProcessingRun.article_id == uid)
    if state:
        q = q.where(ArticleProcessingRun.state == state)
        cq = cq.where(ArticleProcessingRun.state == state)
    total = (await db.execute(cq)).scalar_one()
    q = q.order_by(ArticleProcessingRun.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    items = [_processing_dict(r) for r in rows]
    return PaginatedResponse[dict](items=items, total=total, limit=limit, offset=offset)


@router.get("/processing-runs/{run_id}")
async def get_processing_run(run_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    run = await db.get(ArticleProcessingRun, _parse_uuid(run_id))
    if run is None:
        raise HTTPException(status_code=404, detail="Processing run not found")
    return _processing_dict(run)


def _processing_dict(r: ArticleProcessingRun) -> dict:
    return {
        "id": str(r.id), "article_id": str(r.article_id),
        "processing_identity": r.processing_identity,
        "taxonomy_version": r.taxonomy_version,
        "classification_rule_set_version": r.classification_rule_set_version,
        "extraction_rule_set_version": r.extraction_rule_set_version,
        "pipeline_version": r.pipeline_version,
        "processing_revision": r.processing_revision, "state": r.state,
        "started_at": r.started_at, "completed_at": r.completed_at,
        "result_counts": r.result_counts, "error_code": r.error_code,
        "error_summary": r.error_summary,
    }


@router.post("/processing-runs/{run_id}/retry")
async def retry_processing_run(run_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Retry a failed processing run (§19)."""
    run = await db.get(ArticleProcessingRun, _parse_uuid(run_id))
    if run is None:
        raise HTTPException(status_code=404, detail="Processing run not found")
    if run.state not in ("failed", "superseded"):
        raise HTTPException(status_code=409, detail=f"Run not retryable in state {run.state}")
    run.state = "pending"
    await db.commit()
    return {"id": str(run.id), "state": run.state}


# --- Entities --------------------------------------------------------------
@router.get("/entities")
async def list_entities(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    entity_type: str | None = None,
    search: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List canonical entities with type filter and search (§22)."""
    q = select(IntelligenceEntity).where(IntelligenceEntity.is_active.is_(True))
    cq = select(func.count()).select_from(IntelligenceEntity).where(
        IntelligenceEntity.is_active.is_(True)
    )
    if entity_type:
        q = q.where(IntelligenceEntity.entity_type == entity_type)
        cq = cq.where(IntelligenceEntity.entity_type == entity_type)
    if search:
        pat = f"%{normalize_alias(search)}%"
        q = q.where(IntelligenceEntity.normalized_name.like(pat))
        cq = cq.where(IntelligenceEntity.normalized_name.like(pat))
    total = (await db.execute(cq)).scalar_one()
    q = q.order_by(IntelligenceEntity.canonical_name.asc()).limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    return PaginatedResponse[dict](
        items=[_entity_dict(e) for e in rows], total=total, limit=limit, offset=offset
    )


@router.post("/entities", status_code=status.HTTP_201_CREATED)
async def create_entity(body: EntityCreate, db: AsyncSession = Depends(get_db)) -> dict:
    """Create a canonical entity (§22)."""
    normalized = normalize_alias(body.canonical_name)
    existing = (await db.execute(
        select(IntelligenceEntity).where(
            IntelligenceEntity.entity_type == body.entity_type,
            IntelligenceEntity.normalized_name == normalized,
            IntelligenceEntity.is_active.is_(True),
        )
    )).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Entity with this type and name exists")
    entity = IntelligenceEntity(
        entity_type=body.entity_type, canonical_name=body.canonical_name,
        normalized_name=normalized, description=body.description,
        verification_state="confirmed",
    )
    db.add(entity)
    await db.flush()
    payload = _entity_dict(entity)
    await db.commit()
    return payload


@router.get("/entities/{entity_id}")
async def get_entity(entity_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    entity = await db.get(IntelligenceEntity, _parse_uuid(entity_id))
    if entity is None or not entity.is_active:
        raise HTTPException(status_code=404, detail="Entity not found")
    return _entity_dict(entity)


@router.patch("/entities/{entity_id}")
async def update_entity(entity_id: str, body: EntityUpdate,
                        db: AsyncSession = Depends(get_db)) -> dict:
    """Update permitted entity metadata (§24.2)."""
    entity = await db.get(IntelligenceEntity, _parse_uuid(entity_id))
    if entity is None or not entity.is_active:
        raise HTTPException(status_code=404, detail="Entity not found")
    if body.canonical_name:
        entity.canonical_name = body.canonical_name
        entity.normalized_name = normalize_alias(body.canonical_name)
    if body.description is not None:
        entity.description = body.description
    if body.verification_state is not None:
        entity.verification_state = body.verification_state
    await db.flush()
    payload = _entity_dict(entity)
    await db.commit()
    return payload


@router.get("/entities/{entity_id}/aliases")
async def list_aliases(entity_id: str, db: AsyncSession = Depends(get_db)) -> PaginatedResponse[dict]:
    uid = _parse_uuid(entity_id)
    rows = (await db.execute(
        select(EntityAlias).where(EntityAlias.entity_id == uid)
    )).scalars().all()
    items = [{
        "id": str(a.id), "entity_id": str(a.entity_id), "alias_text": a.alias_text,
        "normalized_alias": a.normalized_alias, "alias_type": a.alias_type,
        "language": a.language, "source": a.source, "verification_state": a.verification_state,
    } for a in rows]
    return PaginatedResponse[dict](items=items, total=len(items), limit=len(items), offset=0)


@router.post("/entities/{entity_id}/aliases", status_code=status.HTTP_201_CREATED)
async def add_alias(entity_id: str, body: AliasCreate, db: AsyncSession = Depends(get_db)) -> dict:
    """Add an alias to a canonical entity (§13)."""
    entity = await db.get(IntelligenceEntity, _parse_uuid(entity_id))
    if entity is None or not entity.is_active:
        raise HTTPException(status_code=404, detail="Entity not found")
    normalized = normalize_alias(body.alias_text)
    alias = EntityAlias(
        entity_id=entity.id, alias_text=body.alias_text, normalized_alias=normalized,
        alias_type=body.alias_type, language=body.language, source=body.source,
        verification_state="verified",
    )
    db.add(alias)
    await db.flush()
    payload = {
        "id": str(alias.id), "entity_id": str(alias.entity_id),
        "alias_text": alias.alias_text, "normalized_alias": alias.normalized_alias,
        "alias_type": alias.alias_type, "verification_state": alias.verification_state,
    }
    await db.commit()
    return payload


@router.get("/entities/{entity_id}/mentions")
async def list_entity_mentions(
    entity_id: str,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List articles mentioning an entity (§22)."""
    uid = _parse_uuid(entity_id)
    cq = select(func.count()).select_from(ArticleEntityMention).where(
        ArticleEntityMention.entity_id == uid
    )
    total = (await db.execute(cq)).scalar_one()
    q = select(ArticleEntityMention).where(ArticleEntityMention.entity_id == uid)\
        .order_by(ArticleEntityMention.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    items = [_mention_dict(m) for m in rows]
    return PaginatedResponse[dict](items=items, total=total, limit=limit, offset=offset)


@router.get("/entities/{entity_id}/relationships")
async def list_entity_relationships(
    entity_id: str,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    uid = _parse_uuid(entity_id)
    from sqlalchemy import or_
    cq = select(func.count()).select_from(RelationshipObservation).where(
        or_(RelationshipObservation.subject_entity_id == uid,
            RelationshipObservation.object_entity_id == uid)
    )
    total = (await db.execute(cq)).scalar_one()
    q = select(RelationshipObservation).where(
        or_(RelationshipObservation.subject_entity_id == uid,
            RelationshipObservation.object_entity_id == uid)
    ).order_by(RelationshipObservation.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    return PaginatedResponse[dict](
        items=[_relationship_dict(r) for r in rows], total=total, limit=limit, offset=offset
    )


# --- Mentions --------------------------------------------------------------
@router.get("/articles/{article_id}/entity-mentions")
async def list_article_mentions(
    article_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    uid = _parse_uuid(article_id)
    cq = select(func.count()).select_from(ArticleEntityMention).where(
        ArticleEntityMention.article_id == uid
    )
    total = (await db.execute(cq)).scalar_one()
    q = select(ArticleEntityMention).where(ArticleEntityMention.article_id == uid)\
        .order_by(ArticleEntityMention.start_offset.asc().nulls_last()).limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    return PaginatedResponse[dict](items=[_mention_dict(m) for m in rows],
                                   total=total, limit=limit, offset=offset)


def _mention_dict(m: ArticleEntityMention) -> dict:
    return {
        "id": str(m.id), "article_id": str(m.article_id),
        "entity_id": str(m.entity_id) if m.entity_id else None,
        "observed_text": m.observed_text, "normalized_text": m.normalized_text,
        "entity_type": m.entity_type, "article_field": m.article_field,
        "extraction_method": m.extraction_method, "occurrence_count": m.occurrence_count,
        "confidence_band": m.confidence_band, "review_state": m.review_state,
    }


async def _get_mention(db: AsyncSession, mid: str) -> ArticleEntityMention:
    m = await db.get(ArticleEntityMention, _parse_uuid(mid))
    if m is None:
        raise HTTPException(status_code=404, detail="Mention not found")
    return m


@router.post("/entity-mentions/{mention_id}/link")
async def link_mention(mention_id: str, body: LinkMentionAction,
                       db: AsyncSession = Depends(get_db)) -> dict:
    """Link an unresolved mention to a canonical entity (§16). Preserves original."""
    m = await _get_mention(db, mention_id)
    entity = await db.get(IntelligenceEntity, _parse_uuid(body.entity_id))
    if entity is None:
        raise HTTPException(status_code=404, detail="Entity not found")
    m.entity_id = entity.id
    m.review_state = ReviewState.CONFIRMED
    await db.commit()
    return _mention_dict(m)


@router.post("/entity-mentions/{mention_id}/reject")
async def reject_mention(mention_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Reject a candidate mention (§16)."""
    m = await _get_mention(db, mention_id)
    m.review_state = ReviewState.REJECTED
    await db.commit()
    return _mention_dict(m)


@router.post("/entity-mentions/{mention_id}/create-entity")
async def create_entity_from_mention(mention_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Create a canonical entity from a candidate mention (§24.2)."""
    m = await _get_mention(db, mention_id)
    if m.entity_id is not None:
        raise HTTPException(status_code=409, detail="Mention already linked to an entity")
    normalized = normalize_alias(m.observed_text)
    existing = (await db.execute(
        select(IntelligenceEntity).where(
            IntelligenceEntity.entity_type == m.entity_type,
            IntelligenceEntity.normalized_name == normalized,
            IntelligenceEntity.is_active.is_(True),
        )
    )).scalar_one_or_none()
    if existing is not None:
        m.entity_id = existing.id
        m.review_state = ReviewState.CONFIRMED
        await db.commit()
        return _mention_dict(m)
    entity = IntelligenceEntity(
        entity_type=m.entity_type, canonical_name=m.observed_text,
        normalized_name=normalized, verification_state="candidate",
    )
    db.add(entity)
    await db.flush()
    m.entity_id = entity.id
    m.review_state = ReviewState.CONFIRMED
    await db.commit()
    return _mention_dict(m)


# --- Indicators ------------------------------------------------------------
@router.get("/indicators")
async def list_indicators(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    indicator_type: str | None = None,
    review_state: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List normalized indicators with filters (§22)."""
    q = select(Indicator)
    cq = select(func.count()).select_from(Indicator)
    if indicator_type:
        q = q.where(Indicator.indicator_type == indicator_type)
        cq = cq.where(Indicator.indicator_type == indicator_type)
    if review_state:
        q = q.where(Indicator.review_state == review_state)
        cq = cq.where(Indicator.review_state == review_state)
    total = (await db.execute(cq)).scalar_one()
    q = q.order_by(Indicator.last_observed_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    items = [{
        "id": str(i.id), "indicator_type": i.indicator_type,
        "normalized_value": i.normalized_value, "review_state": i.review_state,
        "first_observed_at": i.first_observed_at, "last_observed_at": i.last_observed_at,
    } for i in rows]
    return PaginatedResponse[dict](items=items, total=total, limit=limit, offset=offset)


@router.get("/indicators/{indicator_id}")
async def get_indicator(indicator_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    i = await db.get(Indicator, _parse_uuid(indicator_id))
    if i is None:
        raise HTTPException(status_code=404, detail="Indicator not found")
    return {
        "id": str(i.id), "indicator_type": i.indicator_type,
        "normalized_value": i.normalized_value, "review_state": i.review_state,
        "first_observed_at": i.first_observed_at, "last_observed_at": i.last_observed_at,
    }


@router.get("/articles/{article_id}/indicators")
async def list_article_indicators(
    article_id: str,
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    uid = _parse_uuid(article_id)
    q = select(ArticleIndicatorObservation).where(
        ArticleIndicatorObservation.article_id == uid
    )
    rows = (await db.execute(q)).scalars().all()
    items = [{
        "id": str(o.id), "indicator_id": str(o.indicator_id),
        "article_id": str(o.article_id), "observed_value": o.observed_value,
        "appeared_defanged": o.appeared_defanged, "context": o.context,
        "article_field": o.article_field, "occurrence_count": o.occurrence_count,
        "confidence_band": o.confidence_band,
    } for o in rows]
    return PaginatedResponse[dict](items=items, total=len(items), limit=limit, offset=0)


async def _get_indicator(db: AsyncSession, iid: str) -> Indicator:
    i = await db.get(Indicator, _parse_uuid(iid))
    if i is None:
        raise HTTPException(status_code=404, detail="Indicator not found")
    return i


@router.post("/indicators/{indicator_id}/confirm")
async def confirm_indicator(indicator_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    i = await _get_indicator(db, indicator_id)
    i.review_state = ReviewState.CONFIRMED
    await db.commit()
    return {"id": str(i.id), "review_state": i.review_state}


@router.post("/indicators/{indicator_id}/reject")
async def reject_indicator(indicator_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    i = await _get_indicator(db, indicator_id)
    i.review_state = ReviewState.REJECTED
    await db.commit()
    return {"id": str(i.id), "review_state": i.review_state}


# --- Relationships ---------------------------------------------------------
@router.get("/relationships")
async def list_relationships(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    predicate: str | None = None,
    review_state: str | None = None,
    article_id: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    q = select(RelationshipObservation)
    cq = select(func.count()).select_from(RelationshipObservation)
    if predicate:
        q = q.where(RelationshipObservation.predicate == predicate)
        cq = cq.where(RelationshipObservation.predicate == predicate)
    if review_state:
        q = q.where(RelationshipObservation.review_state == review_state)
        cq = cq.where(RelationshipObservation.review_state == review_state)
    if article_id:
        uid = _parse_uuid(article_id)
        q = q.where(RelationshipObservation.source_article_id == uid)
        cq = cq.where(RelationshipObservation.source_article_id == uid)
    total = (await db.execute(cq)).scalar_one()
    q = q.order_by(RelationshipObservation.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(q)).scalars().all()
    return PaginatedResponse[dict](items=[_relationship_dict(r) for r in rows],
                                   total=total, limit=limit, offset=offset)


def _relationship_dict(r: RelationshipObservation) -> dict:
    return {
        "id": str(r.id), "subject_entity_id": str(r.subject_entity_id),
        "predicate": r.predicate, "object_entity_id": str(r.object_entity_id) if r.object_entity_id else None,
        "object_text": r.object_text, "qualifier": r.qualifier,
        "source_article_id": str(r.source_article_id), "evidence_span": r.evidence_span,
        "extraction_method": r.extraction_method, "confidence_band": r.confidence_band,
        "review_state": r.review_state,
    }


async def _get_relationship(db: AsyncSession, rid: str) -> RelationshipObservation:
    r = await db.get(RelationshipObservation, _parse_uuid(rid))
    if r is None:
        raise HTTPException(status_code=404, detail="Relationship not found")
    return r


@router.post("/relationships/{relationship_id}/confirm")
async def confirm_relationship(relationship_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    r = await _get_relationship(db, relationship_id)
    r.review_state = ReviewState.CONFIRMED
    await db.commit()
    return {"id": str(r.id), "review_state": r.review_state}


@router.post("/relationships/{relationship_id}/reject")
async def reject_relationship(relationship_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    r = await _get_relationship(db, relationship_id)
    r.review_state = ReviewState.REJECTED
    await db.commit()
    return {"id": str(r.id), "review_state": r.review_state}
