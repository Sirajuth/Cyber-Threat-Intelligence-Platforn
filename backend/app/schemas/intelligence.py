"""Pydantic schemas for intelligence classification & entity APIs (§22)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ClassificationResponse(BaseModel):
    id: str
    article_id: str
    category: str
    is_primary: bool
    score: float
    confidence_band: str
    taxonomy_version: int
    rule_set_version: int
    processing_revision: int
    review_state: str
    created_at: datetime
    updated_at: datetime


class ClassificationEvidenceResponse(BaseModel):
    id: str
    rule_id: str
    pattern_id: str | None
    article_field: str
    text_span: str
    weight_contribution: float
    is_negative: bool


class EntityCreate(BaseModel):
    entity_type: str = Field(..., min_length=1, max_length=40)
    canonical_name: str = Field(..., min_length=1, max_length=512)
    description: str | None = Field(None, max_length=4000)


class EntityUpdate(BaseModel):
    canonical_name: str | None = Field(None, min_length=1, max_length=512)
    description: str | None = Field(None, max_length=4000)
    verification_state: str | None = Field(None, max_length=30)


class EntityResponse(BaseModel):
    id: str
    entity_type: str
    canonical_name: str
    normalized_name: str
    description: str | None
    verification_state: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AliasCreate(BaseModel):
    alias_text: str = Field(..., min_length=1, max_length=512)
    alias_type: str = Field(..., min_length=1, max_length=30)
    language: str | None = Field(None, max_length=10)
    source: str | None = Field(None, max_length=255)


class AliasResponse(BaseModel):
    id: str
    entity_id: str
    alias_text: str
    normalized_alias: str
    alias_type: str
    language: str | None
    source: str | None
    verification_state: str


class MentionResponse(BaseModel):
    id: str
    article_id: str
    entity_id: str | None
    observed_text: str
    normalized_text: str
    entity_type: str
    article_field: str
    extraction_method: str
    occurrence_count: int
    confidence_band: str
    review_state: str


class IndicatorResponse(BaseModel):
    id: str
    indicator_type: str
    normalized_value: str
    review_state: str
    first_observed_at: datetime
    last_observed_at: datetime


class IndicatorObservationResponse(BaseModel):
    id: str
    indicator_id: str
    article_id: str
    observed_value: str
    appeared_defanged: bool
    context: str | None
    article_field: str
    occurrence_count: int
    confidence_band: str


class RelationshipResponse(BaseModel):
    id: str
    subject_entity_id: str
    predicate: str
    object_entity_id: str | None
    object_text: str
    qualifier: str | None
    source_article_id: str
    evidence_span: str
    extraction_method: str
    confidence_band: str
    review_state: str


class ProcessingRunResponse(BaseModel):
    id: str
    article_id: str
    processing_identity: str
    taxonomy_version: int
    classification_rule_set_version: int
    extraction_rule_set_version: int
    pipeline_version: int
    processing_revision: int
    state: str
    started_at: datetime | None
    completed_at: datetime | None
    result_counts: dict | None
    error_code: str | None
    error_summary: str | None


class ReviewAction(BaseModel):
    reason: str | None = Field(None, max_length=1000)


class SetPrimaryAction(BaseModel):
    category: str = Field(..., min_length=1, max_length=50)
    reason: str | None = Field(None, max_length=1000)


class LinkMentionAction(BaseModel):
    entity_id: str = Field(..., min_length=1)
    reason: str | None = Field(None, max_length=1000)
