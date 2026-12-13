from datetime import date, timedelta
from decimal import Decimal

from apps.recommendations.availability import PantryEntry, RequiredIngredient, check_availability


def req(name, iid, qty, unit, **kw):
    return RequiredIngredient(name=name, ingredient_id=iid, quantity=Decimal(str(qty)) if qty is not None else None, unit=unit, **kw)


def test_full_partial_missing():
    required = [req("Рис", 1, 200, "g"), req("Морква", 2, 2, "pcs"), req("Курка", 3, 400, "g")]
    pantry = {1: PantryEntry(1, Decimal("1"), "kg"), 2: PantryEntry(2, Decimal("1"), "pcs")}
    rep = check_availability(required, pantry)
    statuses = [i.status for i in rep.items]
    assert statuses == ["available", "partial", "missing"]
    assert rep.items[1].missing_quantity == Decimal("1")
    assert rep.missing_count == 2
    assert abs(rep.coverage - (1 + 0.5 + 0) / 3) < 1e-9


def test_conversion_pieces_to_grams():
    eggs = req("Яйця", 1, 110, "g", grams_per_piece=Decimal("55"))
    rep = check_availability([eggs], {1: PantryEntry(1, Decimal("3"), "pcs")})
    assert rep.items[0].status == "available"


def test_unconvertible_quantity_is_reported_not_guessed():
    flour = req("Борошно", 1, 200, "g")
    rep = check_availability([flour], {1: PantryEntry(1, Decimal("1"), "pcs")})
    assert rep.items[0].status == "unknown_quantity"
    assert rep.items[0].coverage == 0.5


def test_to_taste_optional_and_assumed():
    items = [req("Сіль", 1, None, None), req("Зелень", 2, 10, "g", is_optional=True), req("Вода", 3, 500, "ml", assumed_available=True)]
    rep = check_availability(items, {1: PantryEntry(1, Decimal("100"), "g")})
    assert [i.status for i in rep.items] == ["available", "missing", "assumed"]
    assert rep.missing_count == 0  # optional ingredients are not counted
    assert rep.coverage == 1.0


def test_scaling_servings():
    rep = check_availability([req("Рис", 1, 200, "g")], {1: PantryEntry(1, Decimal("300"), "g")}, scale=Decimal(2))
    assert rep.items[0].status == "partial" and rep.items[0].missing_quantity == Decimal("100")


def test_expiring_items_detected():
    today = date(2026, 1, 10)
    rep = check_availability([req("Молоко", 1, 100, "ml")],
                             {1: PantryEntry(1, Decimal("1"), "l", expires_at=today + timedelta(days=2))}, today=today)
    assert rep.expiring_used == 1
