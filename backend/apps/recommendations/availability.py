"""Compare recipe requirements with the user's pantry (quantity-aware, unit-safe)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from apps.catalog.units import UNIT_LABELS, ConversionError, convert, humanize, round_qty


@dataclass
class PantryEntry:
    ingredient_id: int
    quantity: Decimal
    unit: str
    expires_at: date | None = None


@dataclass
class RequiredIngredient:
    name: str
    ingredient_id: int | None
    quantity: Decimal | None  # None = «за смаком»
    unit: str | None
    is_optional: bool = False
    note: str = ""
    grams_per_piece: Decimal | None = None
    density_g_per_ml: Decimal | None = None
    assumed_available: bool = False


@dataclass
class IngredientStatus:
    required: RequiredIngredient
    status: str  # available | partial | missing | unknown_quantity | assumed | declared
    coverage: float  # 0..1
    available_quantity: Decimal | None = None  # in the recipe unit
    missing_quantity: Decimal | None = None  # in the recipe unit
    expiring_soon: bool = False

    def as_dict(self) -> dict:
        req = self.required
        return {
            "ingredient_id": req.ingredient_id,
            "name": req.name,
            "quantity": float(round_qty(req.quantity)) if req.quantity is not None else None,
            "unit": req.unit,
            "unit_label": UNIT_LABELS.get(req.unit, "") if req.unit else "",
            "display": humanize(req.quantity, req.unit),
            "note": req.note,
            "is_optional": req.is_optional,
            "status": self.status,
            "coverage": round(self.coverage, 3),
            "available_quantity": float(round_qty(self.available_quantity)) if self.available_quantity is not None else None,
            "missing_quantity": float(round_qty(self.missing_quantity)) if self.missing_quantity is not None else None,
            "expiring_soon": self.expiring_soon,
        }


@dataclass
class AvailabilityReport:
    items: list[IngredientStatus] = field(default_factory=list)

    @property
    def required_items(self) -> list[IngredientStatus]:
        return [i for i in self.items if not i.required.is_optional]

    @property
    def counted_items(self) -> list[IngredientStatus]:
        """Required ingredients that count towards availability. Basics (water) are excluded so
        they cannot make an empty pantry look partially stocked."""
        return [i for i in self.required_items if i.status != "assumed"]

    @property
    def coverage(self) -> float:
        """Mean quantity coverage over required, non-basic ingredients (0..1)."""
        req = self.counted_items
        return sum(i.coverage for i in req) / len(req) if req else 1.0

    @property
    def have_count(self) -> int:
        return sum(1 for i in self.counted_items if i.status in ("available", "unknown_quantity", "declared"))

    @property
    def missing(self) -> list[IngredientStatus]:
        return [i for i in self.required_items if i.status in ("missing", "partial")]

    @property
    def missing_count(self) -> int:
        return len(self.missing)

    @property
    def available(self) -> list[IngredientStatus]:
        return [i for i in self.items if i.status in ("available", "unknown_quantity", "declared")]

    @property
    def expiring_used(self) -> int:
        return sum(1 for i in self.items if i.expiring_soon and i.status != "missing")


def check_availability(
    required: list[RequiredIngredient],
    pantry: dict[int, PantryEntry],
    scale: Decimal = Decimal(1),
    today: date | None = None,
    expiring_days: int = 3,
    declared: set[int] | frozenset[int] = frozenset(),
) -> AvailabilityReport:
    """``declared`` = ingredient ids the user said they have in the request text ("у мене є курка").
    They count as available with an unknown quantity, but only when the pantry has no record."""
    today = today or date.today()
    report = AvailabilityReport()
    for req in required:
        if scale != 1 and req.quantity is not None:
            req = RequiredIngredient(**{**req.__dict__, "quantity": req.quantity * scale})
        if req.assumed_available:
            report.items.append(IngredientStatus(req, "assumed", 1.0))
            continue
        entry = pantry.get(req.ingredient_id) if req.ingredient_id else None
        if entry is None:
            if req.ingredient_id and req.ingredient_id in declared:
                report.items.append(IngredientStatus(req, "declared", 1.0))
                continue
            report.items.append(IngredientStatus(req, "missing", 0.0, missing_quantity=req.quantity))
            continue
        expiring = bool(entry.expires_at and entry.expires_at <= today + timedelta(days=expiring_days))
        if req.quantity is None or req.unit is None:
            # "за смаком" — any amount in stock is enough.
            report.items.append(IngredientStatus(req, "available", 1.0, expiring_soon=expiring))
            continue
        try:
            have = convert(entry.quantity, entry.unit, req.unit, req)
        except ConversionError:
            # e.g. pantry in pieces, recipe in grams, no piece weight: we know it's there,
            # but cannot verify the amount. Count as half-covered and say so.
            report.items.append(IngredientStatus(req, "unknown_quantity", 0.5, expiring_soon=expiring))
            continue
        if have >= req.quantity:
            report.items.append(IngredientStatus(req, "available", 1.0, available_quantity=have, expiring_soon=expiring))
        else:
            coverage = float(have / req.quantity) if req.quantity else 1.0
            report.items.append(
                IngredientStatus(req, "partial", max(0.0, coverage), available_quantity=have,
                                 missing_quantity=req.quantity - have, expiring_soon=expiring)
            )
    return report
