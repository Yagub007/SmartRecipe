from django.contrib import admin

from .models import (
    DietaryRestriction,
    FavoriteRecipe,
    Ingredient,
    IngredientAlias,
    IngredientAllergen,
    Recipe,
    RecipeIngredient,
    RecipeInteraction,
)


class AliasInline(admin.TabularInline):
    model = IngredientAlias
    extra = 0


class AllergenInline(admin.TabularInline):
    model = IngredientAllergen
    extra = 0


@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "default_unit", "animal_origin", "allergen_info_verified"]
    list_filter = ["category", "animal_origin", "allergen_info_verified"]
    search_fields = ["name", "aliases__alias"]
    inlines = [AliasInline, AllergenInline]


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 0
    autocomplete_fields = ["ingredient"]


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "difficulty", "prep_time", "cook_time", "provenance", "is_verified", "owner"]
    list_filter = ["category", "provenance", "is_verified"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [RecipeIngredientInline]


admin.site.register(DietaryRestriction)
admin.site.register(FavoriteRecipe)
admin.site.register(RecipeInteraction)
