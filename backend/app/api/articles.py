"""Intelligence records (articles) API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.article import Article
from app.schemas.article import ArticleResponse
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/articles", tags=["intelligence"])


def _parse_uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid identifier") from exc


@router.get("", response_model=PaginatedResponse[ArticleResponse])
async def list_articles(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    category: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ArticleResponse]:
    """List collected intelligence articles with pagination and filtering."""
    query = select(Article)
    count_query = select(func.count()).select_from(Article)

    if category:
        query = query.where(Article.category == category)
        count_query = count_query.where(Article.category == category)
    if status_filter:
        query = query.where(Article.status == status_filter)
        count_query = count_query.where(Article.status == status_filter)

    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    query = query.order_by(Article.discovered_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    articles = result.scalars().all()

    return PaginatedResponse[ArticleResponse](
        items=[ArticleResponse.model_validate(a) for a in articles],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{article_id}", response_model=ArticleResponse)
async def get_article(
    article_id: str,
    db: AsyncSession = Depends(get_db),
) -> ArticleResponse:
    """Retrieve a single article by ID."""
    result = await db.execute(select(Article).where(Article.id == _parse_uuid(article_id)))
    article = result.scalar_one_or_none()
    if article is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found")
    return ArticleResponse.model_validate(article)


@router.get("/{article_id}/observations")
async def list_observations(
    article_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List provenance observations for an article (§9)."""
    article_uuid = _parse_uuid(article_id)
    from app.models.article_observation import ArticleObservation

    count_q = (
        select(func.count()).select_from(ArticleObservation)
        .where(ArticleObservation.article_id == article_uuid)
    )
    total = (await db.execute(count_q)).scalar_one()
    q = (
        select(ArticleObservation)
        .where(ArticleObservation.article_id == article_uuid)
        .order_by(ArticleObservation.first_seen_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(q)).scalars().all()
    items = [
        {
            "id": str(o.id),
            "article_id": str(o.article_id),
            "source_id": str(o.source_id) if o.source_id else None,
            "collection_job_id": str(o.collection_job_id) if o.collection_job_id else None,
            "observed_url": o.observed_url,
            "feed_entry_id": o.feed_entry_id,
            "first_seen_at": o.first_seen_at,
            "last_seen_at": o.last_seen_at,
            "observation_count": o.observation_count,
        }
        for o in rows
    ]
    return PaginatedResponse[dict](items=items, total=total, limit=limit, offset=offset)


@router.get("/{article_id}/duplicate-candidates")
async def list_duplicate_candidates(
    article_id: str,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[dict]:
    """List similarity-based duplicate candidates for an article (§11)."""
    article_uuid = _parse_uuid(article_id)
    from app.models.duplicate_candidate import DuplicateCandidate
    from sqlalchemy import or_

    q = select(DuplicateCandidate).where(
        or_(
            DuplicateCandidate.article_a_id == article_uuid,
            DuplicateCandidate.article_b_id == article_uuid,
        )
    )
    rows = (await db.execute(q)).scalars().all()
    items = [
        {
            "id": str(c.id),
            "article_a_id": str(c.article_a_id),
            "article_b_id": str(c.article_b_id),
            "method": c.method,
            "score": c.score,
            "review_state": c.review_state,
            "created_at": c.created_at,
        }
        for c in rows
    ]
    return PaginatedResponse[dict](items=items, total=len(items), limit=len(items), offset=0)


@router.post("/{article_id}/process", status_code=status.HTTP_202_ACCEPTED)
async def process_article_endpoint(
    article_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Enqueue deterministic classification/extraction for an article (§22, async)."""
    from app.services.intelligence.processor import process_article

    uid = _parse_uuid(article_id)
    article = await db.get(Article, uid)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    result = await process_article(db, article_id=uid)
    return {
        "run_id": result.run_id, "state": result.state,
        "revision": result.revision, "reused": result.reused,
    }


@router.post("/{article_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_article_endpoint(
    article_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Reprocess an article creating a new processing revision (§19, §22)."""
    from app.services.intelligence.processor import process_article

    uid = _parse_uuid(article_id)
    article = await db.get(Article, uid)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    result = await process_article(db, article_id=uid, refresh=True)
    return {
        "run_id": result.run_id, "state": result.state,
        "revision": result.revision, "reused": result.reused,
    }
