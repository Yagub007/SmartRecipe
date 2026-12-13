from decimal import Decimal
from types import SimpleNamespace

import pytest

from apps.catalog.units import ConversionError, can_convert, convert, humanize

oil = SimpleNamespace(density_g_per_ml=Decimal("0.92"), grams_per_piece=None)
egg = SimpleNamespace(density_g_per_ml=None, grams_per_piece=Decimal("55"))
flour = SimpleNamespace(density_g_per_ml=None, grams_per_piece=None)


def test_same_dimension_conversions():
    assert convert(1.5, "kg", "g") == Decimal("1500")
    assert convert(250, "ml", "l") == Decimal("0.25")
    assert convert(3, "pcs", "pcs") == Decimal("3")


def test_volume_to_mass_requires_density():
    assert convert(100, "ml", "g", oil) == Decimal("92.00")
    assert round(convert(92, "g", "ml", oil), 2) == Decimal("100.00")
    with pytest.raises(ConversionError):
        convert(100, "ml", "g", flour)
    with pytest.raises(ConversionError):
        convert(100, "ml", "g")


def test_pieces_conversions_require_piece_weight():
    assert convert(2, "pcs", "g", egg) == Decimal("110")
    assert convert(Decimal("0.11"), "kg", "pcs", egg) == Decimal("2")
    with pytest.raises(ConversionError):
        convert(2, "pcs", "g", flour)
    with pytest.raises(ConversionError):
        convert(1, "pcs", "ml", egg)  # no density


def test_can_convert_and_unknown_unit():
    assert can_convert("g", "kg") and not can_convert("g", "ml", flour)
    with pytest.raises(ConversionError):
        convert(1, "cup", "g")


def test_humanize():
    assert humanize(Decimal("1.50"), "kg") == "1.5 кг"
    assert humanize(None, None) == "за смаком"
    assert humanize(Decimal("2.00"), "pcs") == "2 шт"
