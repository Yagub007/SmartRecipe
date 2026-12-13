"""Merge logic that prevents duplicates in pantry and shopping list."""
from __future__ import annotations

from decimal import Decimal

from django.db import transaction

from apps.catalog.units import ConversionError, convert, round_qty

from .models import ShoppingListItem, UserIngredient


def merge_quantity(existing_qty, existing_unit, add_qty, add_unit, ingredient) -> tuple[Decimal, str]:
    """Return the merged (quantity, unit) in the existing unit. Raises ConversionError if impossible."""
    added = convert(add_qty, add_unit, existing_unit, ingredient)
    return round_qty(Decimal(existing_qty) + added), existing_unit


@transaction.atomic
def add_to_pantry(user, ingredient, quantity, unit, expires_at=None, note="") -> tuple[UserIngredient, bool]:
    """Create a pantry item or merge with the existing one. Returns (item, merged)."""
    item = UserIngredient.objects.select_for_update().filter(user=user, ingredient=ingredient).first()
    if item is None:
        return UserIngredient.objects.create(user=user, ingredient=ingredient, quantity=quantity, unit=unit,
                                             expires_at=expires_at, note=note), False
    item.quantity, item.unit = merge_quantity(item.quantity, item.unit, quantity, unit, ingredient)
    if expires_at and (item.expires_at is None or expires_at < item.expires_at):
        item.expires_at = expires_at  # keep the earliest expiry — the conservative choice
    if note:
        item.note = note
    item.save()
    return item, True


@transaction.atomic
def add_to_shopping_list(user, *, ingredient=None, name="", quantity=None, unit=None, source_recipe=None,
                         source_label="") -> tuple[ShoppingListItem, bool]:
    """Add an item, merging with an unpurchased duplicate when units are compatible."""
    qs = ShoppingListItem.objects.select_for_update().filter(user=user, is_purchased=False)
    existing = qs.filter(ingredient=ingredient).first() if ingredient else qs.filter(ingredient__isnull=True, name__iexact=name.strip()).first()
    if existing:
        merged = False
        if quantity is not None and unit:
            if existing.quantity is None:
                existing.quantity, existing.unit = quantity, unit
                merged = True
            else:
                try:
                    existing.quantity, existing.unit = merge_quantity(existing.quantity, existing.unit, quantity, unit, ingredient)
                    merged = True
                except ConversionError:
                    merged = False
        if merged or quantity is None:
            if source_label and source_label not in existing.source_label:
                existing.source_label = (existing.source_label + ", " + source_label).strip(", ")[:160]
            existing.save()
            return existing, True
    item = ShoppingListItem.objects.create(
        user=user, ingredient=ingredient, name=(ingredient.name if ingredient else name.strip())[:120],
        quantity=quantity, unit=unit if quantity is not None else None, source_recipe=source_recipe,
        source_label=source_label[:160],
    )
    return item, False
