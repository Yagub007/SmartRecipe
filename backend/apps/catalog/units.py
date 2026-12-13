"""Measurement units and safe conversions.

Rules:
* mass ↔ mass (g, kg) and volume ↔ volume (ml, l) are always convertible;
* mass ↔ volume only with an ingredient-specific density (g/ml);
* pieces ↔ mass only with an ingredient-specific piece weight;
* pieces ↔ volume only with both piece weight and density.
Anything else raises ConversionError — we never guess.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

from django.db import models


class Unit(models.TextChoices):
    G = "g", "г"
    KG = "kg", "кг"
    ML = "ml", "мл"
    L = "l", "л"
    PCS = "pcs", "шт"


UNIT_LABELS = {u.value: u.label for u in Unit}
_MASS = {"g": Decimal(1), "kg": Decimal(1000)}
_VOLUME = {"ml": Decimal(1), "l": Decimal(1000)}


class ConversionError(ValueError):
    pass


class HasConversionData(Protocol):
    grams_per_piece: Decimal | None
    density_g_per_ml: Decimal | None


def dimension(unit: str) -> str:
    if unit in _MASS:
        return "mass"
    if unit in _VOLUME:
        return "volume"
    if unit == "pcs":
        return "count"
    raise ConversionError(f"Невідома одиниця виміру: {unit}")


def _to_grams(qty: Decimal, unit: str, ing: HasConversionData | None) -> Decimal:
    dim = dimension(unit)
    if dim == "mass":
        return qty * _MASS[unit]
    if dim == "volume":
        density = getattr(ing, "density_g_per_ml", None)
        if not density:
            raise ConversionError("Немає густини продукту для переведення об'єму у вагу.")
        return qty * _VOLUME[unit] * Decimal(density)
    gpp = getattr(ing, "grams_per_piece", None)
    if not gpp:
        raise ConversionError("Немає ваги однієї штуки для переведення.")
    return qty * Decimal(gpp)


def _from_grams(grams: Decimal, unit: str, ing: HasConversionData | None) -> Decimal:
    dim = dimension(unit)
    if dim == "mass":
        return grams / _MASS[unit]
    if dim == "volume":
        density = getattr(ing, "density_g_per_ml", None)
        if not density:
            raise ConversionError("Немає густини продукту для переведення ваги в об'єм.")
        return grams / Decimal(density) / _VOLUME[unit]
    gpp = getattr(ing, "grams_per_piece", None)
    if not gpp:
        raise ConversionError("Немає ваги однієї штуки для переведення.")
    return grams / Decimal(gpp)


def convert(quantity, from_unit: str, to_unit: str, ingredient: HasConversionData | None = None) -> Decimal:
    qty = Decimal(str(quantity))
    if from_unit == to_unit:
        return qty
    d_from, d_to = dimension(from_unit), dimension(to_unit)
    if d_from == d_to == "mass":
        return qty * _MASS[from_unit] / _MASS[to_unit]
    if d_from == d_to == "volume":
        return qty * _VOLUME[from_unit] / _VOLUME[to_unit]
    return _from_grams(_to_grams(qty, from_unit, ingredient), to_unit, ingredient)


def can_convert(from_unit: str, to_unit: str, ingredient: HasConversionData | None = None) -> bool:
    try:
        convert(Decimal(1), from_unit, to_unit, ingredient)
        return True
    except ConversionError:
        return False


def round_qty(value: Decimal | float | None, places: str = "0.01") -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP).normalize()


def humanize(quantity, unit: str | None) -> str:
    if quantity is None or unit is None:
        return "за смаком"
    q = round_qty(quantity)
    text = format(q, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return f"{text} {UNIT_LABELS.get(unit, unit)}"
