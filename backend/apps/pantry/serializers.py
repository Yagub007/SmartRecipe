from datetime import date
from decimal import Decimal

from rest_framework import serializers

from apps.catalog.models import Ingredient
from apps.catalog.units import UNIT_LABELS, Unit, can_convert, humanize

from .models import ShoppingListItem, UserIngredient

UNIT_ERRORS = {"invalid_choice": "Непідтримувана одиниця виміру."}


def _ingredient_brief(ing):
    if ing is None:
        return None
    return {"id": ing.id, "name": ing.name, "category": ing.category, "category_label": ing.get_category_display()}


class PantryItemSerializer(serializers.ModelSerializer):
    ingredient_id = serializers.PrimaryKeyRelatedField(
        source="ingredient", queryset=Ingredient.objects.all(), write_only=True,
        error_messages={"does_not_exist": "Інгредієнт не знайдено.", "required": "Оберіть інгредієнт."},
    )
    ingredient = serializers.SerializerMethodField()
    unit = serializers.ChoiceField(choices=Unit.choices, error_messages=UNIT_ERRORS)
    unit_label = serializers.SerializerMethodField()
    display = serializers.SerializerMethodField()
    days_to_expiry = serializers.SerializerMethodField()
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, coerce_to_string=False,
                                        error_messages={"invalid": "Вкажіть число.", "required": "Вкажіть кількість."})

    class Meta:
        model = UserIngredient
        fields = ["id", "ingredient_id", "ingredient", "quantity", "unit", "unit_label", "display", "expires_at",
                  "days_to_expiry", "note", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_ingredient(self, obj):
        return _ingredient_brief(obj.ingredient)

    def get_unit_label(self, obj):
        return UNIT_LABELS.get(obj.unit, obj.unit)

    def get_display(self, obj):
        return humanize(obj.quantity, obj.unit)

    def get_days_to_expiry(self, obj):
        return (obj.expires_at - date.today()).days if obj.expires_at else None

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Кількість має бути більшою за нуль.")
        if value > Decimal("100000"):
            raise serializers.ValidationError("Занадто велика кількість.")
        return value

    def validate(self, attrs):
        ingredient = attrs.get("ingredient") or (self.instance.ingredient if self.instance else None)
        unit = attrs.get("unit") or (self.instance.unit if self.instance else None)
        if ingredient and unit and not can_convert(unit, ingredient.default_unit, ingredient):
            raise serializers.ValidationError({
                "unit": f"Для «{ingredient.name}» не можна використати одиницю «{UNIT_LABELS[unit]}» — "
                        f"немає надійних даних для перерахунку. Оберіть «{UNIT_LABELS[ingredient.default_unit]}»."
            })
        if self.instance and "ingredient" in attrs and attrs["ingredient"] != self.instance.ingredient:
            raise serializers.ValidationError({"ingredient_id": "Інгредієнт позиції змінювати не можна."})
        return attrs


class ShoppingItemSerializer(serializers.ModelSerializer):
    ingredient_id = serializers.PrimaryKeyRelatedField(
        source="ingredient", queryset=Ingredient.objects.all(), write_only=True, required=False, allow_null=True,
        error_messages={"does_not_exist": "Інгредієнт не знайдено."},
    )
    ingredient = serializers.SerializerMethodField()
    unit = serializers.ChoiceField(choices=Unit.choices, required=False, allow_null=True, error_messages=UNIT_ERRORS)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, coerce_to_string=False, required=False,
                                        allow_null=True, error_messages={"invalid": "Вкажіть число."})
    name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    display = serializers.SerializerMethodField()

    class Meta:
        model = ShoppingListItem
        fields = ["id", "ingredient_id", "ingredient", "name", "quantity", "unit", "display", "is_purchased",
                  "source_label", "created_at", "updated_at"]
        read_only_fields = ["id", "source_label", "created_at", "updated_at"]

    def get_ingredient(self, obj):
        return _ingredient_brief(obj.ingredient)

    def get_display(self, obj):
        return humanize(obj.quantity, obj.unit) if obj.quantity is not None else ""

    def validate(self, attrs):
        ingredient = attrs.get("ingredient", self.instance.ingredient if self.instance else None)
        name = (attrs.get("name") or "").strip()
        if not self.instance and not ingredient and not name:
            raise serializers.ValidationError({"name": "Вкажіть назву або оберіть інгредієнт."})
        if ingredient and not name:
            attrs["name"] = ingredient.name
        qty = attrs.get("quantity", self.instance.quantity if self.instance else None)
        unit = attrs.get("unit", self.instance.unit if self.instance else None)
        if qty is not None and qty <= 0:
            raise serializers.ValidationError({"quantity": "Кількість має бути більшою за нуль."})
        if qty is not None and not unit:
            raise serializers.ValidationError({"unit": "Оберіть одиницю виміру."})
        if ingredient and unit and not can_convert(unit, ingredient.default_unit, ingredient):
            raise serializers.ValidationError({"unit": f"Для «{ingredient.name}» ця одиниця не підтримується."})
        return attrs
