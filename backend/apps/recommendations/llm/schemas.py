"""Pydantic schemas for structured LLM output. Anything not matching is rejected."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

UnitLiteral = Literal["g", "kg", "ml", "l", "pcs"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class ParsedRequest(_Strict):
    max_total_time_minutes: int | None = Field(default=None, ge=1, le=600)
    meal_categories: list[str] = Field(default_factory=list, max_length=7)
    mentioned_ingredients: list[str] = Field(default_factory=list, max_length=30)
    excluded_ingredients: list[str] = Field(default_factory=list, max_length=30)
    dietary_exclusions: list[str] = Field(default_factory=list, max_length=12)
    servings: int | None = Field(default=None, ge=1, le=20)
    preferences: list[str] = Field(default_factory=list, max_length=8)


class RankingFactor(_Strict):
    """One feature contribution of the local ML ranker (LLM providers leave ``factors`` empty)."""

    feature: str = Field(max_length=40)
    label: str = Field(max_length=80)
    contribution: float = Field(ge=-100, le=100)


class RankedItem(_Strict):
    recipe_id: int
    rank: int = Field(ge=1, le=50)
    reason: str = Field(min_length=3, max_length=600)
    adaptation_tips: str | None = Field(default=None, max_length=400)
    model_score: float | None = None
    factors: list[RankingFactor] = Field(default_factory=list, max_length=8)


class GeneratedIngredient(_Strict):
    name: str = Field(min_length=2, max_length=80)
    quantity: float | None = Field(default=None, gt=0, le=10000)
    unit: UnitLiteral | None = None

    @field_validator("unit", mode="before")
    @classmethod
    def _unit(cls, v):
        if v in ("", "null", None):
            return None
        aliases = {"г": "g", "гр": "g", "кг": "kg", "мл": "ml", "л": "l", "шт": "pcs", "piece": "pcs", "pieces": "pcs"}
        return aliases.get(str(v).strip().lower(), v)


class GeneratedRecipe(_Strict):
    name: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=400)
    servings: int = Field(ge=1, le=12)
    total_time_minutes: int = Field(ge=1, le=600)
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    category: Literal["breakfast", "main", "soup", "salad", "side", "snack", "dessert"] = "main"
    ingredients: list[GeneratedIngredient] = Field(min_length=2, max_length=25)
    steps: list[str] = Field(min_length=1, max_length=15)
    reason: str = Field(min_length=3, max_length=600)

    @field_validator("steps")
    @classmethod
    def _steps(cls, v: list[str]):
        steps = [s.strip() for s in v if s and s.strip()]
        if not steps:
            raise ValueError("steps must not be empty")
        if any(len(s) > 500 for s in steps):
            raise ValueError("step too long")
        return steps


class RankingResponse(_Strict):
    ranked: list[RankedItem] = Field(default_factory=list, max_length=20)
    generated: list[GeneratedRecipe] = Field(default_factory=list, max_length=3)
    summary: str | None = Field(default=None, max_length=600)
