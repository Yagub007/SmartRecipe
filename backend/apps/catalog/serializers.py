from rest_framework import serializers

from .models import Allergen, Ingredient, IngredientCategory
from .units import UNIT_LABELS, dimension

ALLERGEN_LABELS = dict(Allergen.choices)


class IngredientSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    default_unit_label = serializers.SerializerMethodField()
    allergens = serializers.SerializerMethodField()
    aliases = serializers.SerializerMethodField()
    supported_units = serializers.SerializerMethodField()

    class Meta:
        model = Ingredient
        fields = ["id", "name", "category", "category_label", "default_unit", "default_unit_label", "animal_origin",
                  "allergens", "allergen_info_verified", "aliases", "supported_units"]

    def get_default_unit_label(self, obj):
        return UNIT_LABELS.get(obj.default_unit, obj.default_unit)

    def get_allergens(self, obj):
        return [{"code": a.allergen, "label": ALLERGEN_LABELS.get(a.allergen, a.allergen), "presence": a.presence}
                for a in obj.allergens.all()]

    def get_aliases(self, obj):
        return [a.alias for a in obj.aliases.all()][:6]

    def get_supported_units(self, obj):
        """Units the user can enter for this ingredient without unsafe conversions."""
        dim_units = {"mass": ["g", "kg"], "volume": ["ml", "l"], "count": ["pcs"]}
        units = list(dim_units[dimension(obj.default_unit)])
        if obj.grams_per_piece and "pcs" not in units:
            units.append("pcs")
        if obj.grams_per_piece or obj.density_g_per_ml:
            for u in ("g", "kg"):
                if u not in units:
                    units.append(u)
        if obj.density_g_per_ml:
            for u in ("ml", "l"):
                if u not in units:
                    units.append(u)
        return units


CATEGORY_CHOICES = IngredientCategory.choices
