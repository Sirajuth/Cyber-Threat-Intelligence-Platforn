"""Common response schemas."""

from __future__ import annotations

from typing import Generic, TypeVar
from datetime import datetime
from uuid import UUID
from typing import Annotated

from pydantic import BeforeValidator

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


# Serializes a UUID into its string form for response schemas.
def _uuid_to_str(value: object) -> object:
    return str(value) if isinstance(value, UUID) else value


# Annotated scalar field type for nullable UUID identifiers.
UuidStr = Annotated[str, BeforeValidator(_uuid_to_str)]
UuidStrNullable = Annotated[str | None, BeforeValidator(_uuid_to_str)]


class ORMModel(BaseModel):
    """Base schema enabling ORM mode."""

    model_config = ConfigDict(from_attributes=True, json_encoders={UUID: str, datetime: None})


class PaginationParams(BaseModel):
    """Pagination query parameters."""

    limit: int = 20
    offset: int = 0


class PaginatedResponse(BaseModel, Generic[T]):
    """A paginated list response envelope."""

    items: list[T]
    total: int
    limit: int
    offset: int


class MessageResponse(BaseModel):
    """A simple message response."""

    message: str
