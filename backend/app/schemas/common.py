"""Shared Pydantic configuration: snake_case internally, camelCase on the wire."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in tail)


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
        str_strip_whitespace=True,
    )


TRANSACTION_TYPES = ("income", "expense")
TRANSACTION_CATEGORIES = (
    "salary",
    "freelance",
    "investment",
    "food",
    "shopping",
    "transport",
    "bills",
    "entertainment",
    "health",
    "education",
    "housing",
    "other",
)
PRODUCT_CATEGORIES = (
    "electronics",
    "audio",
    "home",
    "fashion",
    "fitness",
    "education",
    "other",
)
GOAL_COLORS = ("blue", "teal", "violet", "amber", "emerald", "rose")
