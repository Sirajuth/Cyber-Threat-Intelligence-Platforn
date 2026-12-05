"""Intelligence processing pipeline (Milestone 3 §19-§20).

Sequential deterministic workflow per article:
 1. Load immutable article input.
 2. Extract high-confidence structured identifiers (CVE, ATT&CK).
 3. Extract indicator candidates.
 4. Match curated aliases -> entity mentions.
 5. Apply classification rules.
 6. Create conservative relationship observations.
 7. Persist transactionally.
 8. Update processing state.

Idempotency: a deterministic processing identity (article + content fingerprint +
taxonomy/rule/pipeline versions) governs reuse. Repeated requests reuse the
existing completed result; failed runs retry; rule updates create a new revision.
Superseded results are retained, never silently deleted. No workflow framework.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.article import Article
from app.models.enums import (
    ArticleField,
    ArticleStatus,
    ConfidenceBand,
    ExtractionMethod,
    ProcessingState,
    ReviewState,
)
from app.models.intelligence.classification import ArticleClassification, ClassificationEvidence
from app.models.intelligence.entity import IntelligenceEntity
from app.models.intelligence.indicator import ArticleIndicatorObservation, Indicator
from app.models.intelligence.mention import ArticleEntityMention
from app.models.intelligence.processing import ArticleProcessingRun
from app.models.intelligence.relationship import RelationshipObservation
from app.models.intelligence.taxonomy import (
    ClassificationRule,
    ClassificationRuleSet,
)
from app.services.intelligence.taxonomy import (
    CLASSIFICATION_RULE_SET_VERSION,
    EXTRACTION_RULE_SET_VERSION,
    PIPELINE_VERSION,
    TAXONOMY_VERSION,
)
from app.services.intelligence import classification_engine as ce
from app.services.intelligence import entities as ent_svc
from app.services.intelligence import extraction as ex
from app.services.intelligence import relationships as rel_svc

logger = structlog.get_logger(__name__)


def compute_processing_identity(
    *,
    article_id: str,
    content_fingerprint: str | None,
) -> str:
    """Deterministic processing identity (§19). Never a Celery task ID."""
    parts = [
        str(article_id),
        content_fingerprint or "no-fingerprint",
        str(TAXONOMY_VERSION),
        str(CLASSIFICATION_RULE_SET_VERSION),
        str(EXTRACTION_RULE_SET_VERSION),
        str(PIPELINE_VERSION),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


@dataclass
class ProcessingResult:
    run_id: str
    state: str
    revision: int
    reused: bool
    counts: dict


async def _load_rules(session: AsyncSession) -> list[ce.CompiledRule]:
    """Load active classification rules from the DB and compile them."""
    from app.models.intelligence.taxonomy import ClassificationRule, ClassificationRuleSet

    result = await session.execute(
        select(ClassificationRule, ClassificationRuleSet.version)
        .join(ClassificationRuleSet, ClassificationRule.rule_set_id == ClassificationRuleSet.id)
        .where(ClassificationRule.enabled.is_(True), ClassificationRuleSet.is_active.is_(True))
    )
    compiled: list[ce.CompiledRule] = []
    for rule, _version in result.all():
        try:
            compiled.append(ce.compile_rule(
                rule.rule_id, rule.target_category, rule.definition,
                weight=rule.weight, priority=rule.priority,
            ))
        except ce.RuleDefinitionError as exc:
            logger.warning("invalid_rule_skipped", rule_id=rule.rule_id, error=str(exc))
    return compiled


async def process_article(
    session: AsyncSession,
    *,
    article_id,
    refresh: bool = False,
) -> ProcessingResult:
    """Run the deterministic intelligence pipeline for one article (§20)."""
    article = await session.get(Article, article_id)
    if article is None:
        raise ValueError(f"Article {article_id} not found")

    identity = compute_processing_identity(
        article_id=str(article.id),
        content_fingerprint=article.content_fingerprint,
    )

    # Idempotency: reuse the latest run for this identity unless refresh.
    latest_result = await session.execute(
        select(ArticleProcessingRun)
        .where(ArticleProcessingRun.article_id == article.id)
        .where(ArticleProcessingRun.processing_identity == identity)
        .order_by(ArticleProcessingRun.processing_revision.desc())
        .limit(1)
    )
    existing = latest_result.scalar_one_or_none()

    if existing is not None and not refresh:
        if existing.state in (ProcessingState.PENDING, ProcessingState.RUNNING):
            return ProcessingResult(str(existing.id), existing.state,
                                    existing.processing_revision, True, {})
        if existing.state == ProcessingState.COMPLETED:
            return ProcessingResult(str(existing.id), existing.state,
                                    existing.processing_revision, True,
                                    existing.result_counts or {})
        # FAILED: retry in place.
        run = existing
        run.state = ProcessingState.RUNNING
        run.started_at = datetime.now(timezone.utc)
        run.error_code = None
        run.error_summary = None
    elif existing is not None and refresh:
        run = ArticleProcessingRun(
            article_id=article.id,
            processing_identity=identity,
            content_fingerprint=article.content_fingerprint,
            taxonomy_version=TAXONOMY_VERSION,
            classification_rule_set_version=CLASSIFICATION_RULE_SET_VERSION,
            extraction_rule_set_version=EXTRACTION_RULE_SET_VERSION,
            pipeline_version=PIPELINE_VERSION,
            processing_revision=existing.processing_revision + 1,
            state=ProcessingState.RUNNING,
            started_at=datetime.now(timezone.utc),
        )
        session.add(run)
        await session.flush()
    else:
        run = ArticleProcessingRun(
            article_id=article.id,
            processing_identity=identity,
            content_fingerprint=article.content_fingerprint,
            taxonomy_version=TAXONOMY_VERSION,
            classification_rule_set_version=CLASSIFICATION_RULE_SET_VERSION,
            extraction_rule_set_version=EXTRACTION_RULE_SET_VERSION,
            pipeline_version=PIPELINE_VERSION,
            processing_revision=1,
            state=ProcessingState.RUNNING,
            started_at=datetime.now(timezone.utc),
        )
        session.add(run)
        await session.flush()

    try:
        counts = await _run_pipeline(session, article=article, run=run)
    except Exception as exc:  # noqa: BLE001
        run.state = ProcessingState.FAILED
        run.completed_at = datetime.now(timezone.utc)
        run.error_code = "PROCESSING_ERROR"
        run.error_summary = str(exc)[:2000]
        await session.commit()
        raise

    run.state = ProcessingState.COMPLETED
    run.completed_at = datetime.now(timezone.utc)
    run.result_counts = counts
    article.status = ArticleStatus.CLASSIFIED
    await session.commit()

    return ProcessingResult(str(run.id), run.state, run.processing_revision, False, counts)


async def _run_pipeline(session: AsyncSession, *, article: Article, run: ArticleProcessingRun) -> dict:
    """Execute pipeline steps 1-8 and persist results (§20)."""
    title = article.title or ""
    text = article.normalized_text or article.content or ""

    # Step 2: high-confidence structured identifiers.
    cves = ex.extract_cves(title, text)
    attacks = ex.extract_attack_ids(title, text)

    # Step 3: indicator candidates.
    indicators = ex.extract_indicators(title, text)

    # Step 4: curated alias matching -> entity mentions.
    alias_index = await ent_svc.load_alias_index(session)
    haystack = f"{title}\n{text}"
    alias_matches = ent_svc.match_aliases_in_text(haystack, alias_index)

    # Step 6 (mentions): persist entity mentions idempotently.
    mention_count = await _persist_mentions(session, article=article, matches=alias_matches, run=run)

    # Known entity names for conservative relationship extraction.
    known_names = {m.normalized_text for m in alias_matches}
    # Also include CVE/ATT&CK as object references for EXPLOITS.
    for c in cves:
        known_names.add(c.normalized.lower())

    # Step 7: conservative relationships.
    relationship_count = await _persist_relationships(
        session, article=article, run=run, text=haystack, known_names=known_names
    )

    # Step 5: classification.
    classification_count = await _persist_classification(
        session, article=article, run=run, cves=cves, attacks=attacks
    )

    # Persist indicators + CVE/ATT&CK mentions.
    indicator_count = await _persist_indicators(session, article=article, indicators=indicators)
    await _persist_identifier_mentions(session, article=article, cves=cves, attacks=attacks, run=run)

    return {
        "classifications": classification_count,
        "mentions": mention_count,
        "indicators": indicator_count,
        "relationships": relationship_count,
        "cves": len(cves),
        "attack_ids": len(attacks),
    }


async def _persist_mentions(session: AsyncSession, *, article, matches, run) -> int:
    count = 0
    for m in matches:
        existing = await session.execute(
            select(ArticleEntityMention).where(
                ArticleEntityMention.article_id == article.id,
                ArticleEntityMention.normalized_text == m.normalized_text,
                ArticleEntityMention.entity_type == m.entity_type,
                ArticleEntityMention.article_field == ArticleField.TEXT,
            )
        )
        row = existing.scalar_one_or_none()
        if row is not None:
            row.occurrence_count = max(row.occurrence_count, m.occurrence_count)
            continue
        session.add(ArticleEntityMention(
            article_id=article.id, entity_id=m.entity_id,
            observed_text=m.observed_text[:512], normalized_text=m.normalized_text[:512],
            entity_type=m.entity_type, start_offset=m.start_offset, end_offset=m.end_offset,
            article_field=ArticleField.TEXT, extraction_method=ExtractionMethod.ALIAS_MATCH,
            rule_set_version=run.extraction_rule_set_version,
            occurrence_count=m.occurrence_count, confidence_band=m.confidence_band,
            review_state=ReviewState.AUTO_ACCEPTED if m.entity_id else ReviewState.PENDING_REVIEW,
        ))
        count += 1
    await session.flush()
    return count


async def _persist_identifier_mentions(session: AsyncSession, *, article, cves, attacks, run) -> None:
    """Ensure CVE / ATT&CK values have entity mentions for review/linking."""
    for c in cves:
        await _upsert_identifier_mention(session, article=article, run=run,
                                         entity_type="vulnerability", value=c.value,
                                         method=ExtractionMethod.REGEX_CVE, band=ConfidenceBand.HIGH)
    for a in attacks:
        await _upsert_identifier_mention(session, article=article, run=run,
                                         entity_type="attack_technique", value=a.value,
                                         method=ExtractionMethod.REGEX_ATTACK, band=ConfidenceBand.HIGH)
    await session.flush()


async def _upsert_identifier_mention(session: AsyncSession, *, article, run, entity_type: str,
                                     value: str, method: str, band: str) -> None:
    existing = await session.execute(
        select(ArticleEntityMention).where(
            ArticleEntityMention.article_id == article.id,
            ArticleEntityMention.normalized_text == value.lower(),
            ArticleEntityMention.entity_type == entity_type,
            ArticleEntityMention.article_field == ArticleField.TEXT,
        )
    )
    if existing.scalar_one_or_none() is not None:
        return
    session.add(ArticleEntityMention(
        article_id=article.id, entity_id=None, observed_text=value[:512],
        normalized_text=value.lower()[:512], entity_type=entity_type,
        article_field=ArticleField.TEXT, extraction_method=method,
        rule_set_version=run.extraction_rule_set_version, occurrence_count=1,
        confidence_band=band, review_state=ReviewState.PENDING_REVIEW,
    ))


async def _persist_indicators(session: AsyncSession, *, article, indicators) -> int:
    count = 0
    for item in indicators:
        existing = await session.execute(
            select(Indicator).where(
                Indicator.indicator_type == item.kind,
                Indicator.normalized_value == item.normalized,
            )
        )
        indicator = existing.scalar_one_or_none()
        if indicator is None:
            indicator = Indicator(
                indicator_type=item.kind, normalized_value=item.normalized,
                review_state=ReviewState.PENDING_REVIEW,
            )
            session.add(indicator)
            await session.flush()
            count += 1
        else:
            indicator.last_observed_at = datetime.now(timezone.utc)

        obs = await session.execute(
            select(ArticleIndicatorObservation).where(
                ArticleIndicatorObservation.indicator_id == indicator.id,
                ArticleIndicatorObservation.article_id == article.id,
                ArticleIndicatorObservation.observed_value == item.value,
            )
        )
        if obs.scalar_one_or_none() is None:
            session.add(ArticleIndicatorObservation(
                indicator_id=indicator.id, article_id=article.id,
                observed_value=item.value[:1024],
                appeared_defanged=item.appeared_defanged,
                context=item.text_span[:240], article_field=item.article_field,
                occurrence_count=item.occurrence_count,
                confidence_band=item.confidence_band,
            ))
    await session.flush()
    return count


async def _persist_classification(session: AsyncSession, *, article, run, cves, attacks) -> int:
    compiled_rules = await _load_rules(session)
    article_input = ce.ArticleInput(
        article_id=str(article.id), title=article.title or "",
        text=article.normalized_text or article.content or "",
        source_type=None, language=article.language or "en",
        cves=[c.value for c in cves], attack_ids=[a.value for a in attacks],
    )
    outcome = ce.classify_article(article_input, compiled_rules)

    count = 0
    for result in outcome.results:
        existing = await session.execute(
            select(ArticleClassification).where(
                ArticleClassification.article_id == article.id,
                ArticleClassification.category == result["category"],
                ArticleClassification.processing_revision == run.processing_revision,
            )
        )
        if existing.scalar_one_or_none() is not None:
            continue
        classification = ArticleClassification(
            article_id=article.id, category=result["category"],
            is_primary=result["is_primary"], score=result["score"],
            confidence_band=result["band"], taxonomy_version=TAXONOMY_VERSION,
            rule_set_version=CLASSIFICATION_RULE_SET_VERSION,
            processing_revision=run.processing_revision,
            review_state=ce.review_state_for_band(result["band"]),
        )
        session.add(classification)
        await session.flush()
        count += 1
        for ev in result["evidence"]:
            session.add(ClassificationEvidence(
                classification_id=classification.id, rule_id=ev.rule_id,
                pattern_id=ev.pattern_id, article_field=ev.article_field,
                text_span=ev.text_span[:240], weight_contribution=ev.weight_contribution,
                is_negative=ev.is_negative,
            ))

    # Mark superseded prior-revision classifications for traceability (§19).
    await session.execute(
        ArticleClassification.__table__.update()
        .where(
            ArticleClassification.article_id == article.id,
            ArticleClassification.processing_revision < run.processing_revision,
            ArticleClassification.review_state != ReviewState.SUPERSEDED,
        )
        .values(review_state=ReviewState.SUPERSEDED)
    )
    await session.flush()
    return count


async def _persist_relationships(session: AsyncSession, *, article, run, text, known_names) -> int:
    # Resolve subject/object to canonical entity ids where possible.
    name_to_entity: dict[str, str] = {}
    if known_names:
        result = await session.execute(
            select(IntelligenceEntity).where(
                IntelligenceEntity.normalized_name.in_(list(known_names))
            )
        )
        for entity in result.scalars():
            name_to_entity[entity.normalized_name.lower()] = str(entity.id)

    candidates = rel_svc.extract_relationships(text, known_names)
    count = 0
    for c in candidates:
        subj_id = name_to_entity.get(c.subject_text.lower())
        obj_id = name_to_entity.get(c.object_text.lower())
        if subj_id is None:
            continue  # conservative: only persist when subject resolves
        existing = await session.execute(
            select(RelationshipObservation).where(
                RelationshipObservation.subject_entity_id == subj_id,
                RelationshipObservation.predicate == c.predicate,
                RelationshipObservation.object_text == c.object_text,
                RelationshipObservation.source_article_id == article.id,
            )
        )
        if existing.scalar_one_or_none() is not None:
            continue
        session.add(RelationshipObservation(
            subject_entity_id=subj_id, predicate=c.predicate,
            object_entity_id=obj_id, object_text=c.object_text[:512],
            qualifier=c.qualifier, source_article_id=article.id,
            evidence_span=c.evidence_span[:240],
            extraction_method=ExtractionMethod.RELATIONSHIP_PATTERN,
            rule_set_version=run.extraction_rule_set_version,
            confidence_band=c.confidence_band, review_state=c.review_state,
        ))
        count += 1
    await session.flush()
    return count
