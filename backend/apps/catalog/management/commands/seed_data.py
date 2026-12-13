"""Idempotent development seed: ingredients, aliases, allergens, restrictions, recipes.

Usage: python manage.py seed_data [--demo-user]
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalog import seed_data as data
from apps.catalog.models import (
    DietaryRestriction,
    Ingredient,
    IngredientAlias,
    IngredientAllergen,
    IngredientSubstitution,
    Recipe,
    RecipeIngredient,
)
from apps.catalog.normalization import normalize_name


class Command(BaseCommand):
    help = "Seed the curated ingredient/recipe catalog (safe to run repeatedly)."

    def add_arguments(self, parser):
        parser.add_argument("--demo-user", action="store_true", help="Create demo@smartrecipe.local with a sample pantry")

    @transaction.atomic
    def handle(self, *args, **options):
        ingredients = self._seed_ingredients()
        self._seed_restrictions()
        self._seed_recipes(ingredients)
        self._seed_substitutions(ingredients)
        if options["demo_user"]:
            self._seed_demo_user(ingredients)
        self.stdout.write(self.style.SUCCESS(
            f"Seeded {len(ingredients)} ingredients, {len(data.RESTRICTIONS)} restrictions, {len(data.RECIPES)} recipes, "
            f"{len(data.SUBSTITUTIONS)} substitutions."
        ))

    def _seed_ingredients(self) -> dict[str, Ingredient]:
        result = {}
        for key, (name, category, unit, origin, allergens, aliases, gpp, density, verified, assumed) in data.INGREDIENTS.items():
            ing, _ = Ingredient.objects.update_or_create(
                normalized_name=normalize_name(name),
                defaults=dict(
                    name=name, category=category, default_unit=unit, animal_origin=origin,
                    allergen_info_verified=verified, assumed_available=assumed,
                    grams_per_piece=Decimal(str(gpp)) if gpp else None,
                    density_g_per_ml=Decimal(str(density)) if density else None,
                ),
            )
            IngredientAllergen.objects.filter(ingredient=ing).exclude(allergen__in=allergens.keys()).delete()
            for allergen, presence in allergens.items():
                IngredientAllergen.objects.update_or_create(ingredient=ing, allergen=allergen, defaults={"presence": presence})
            for alias in aliases:
                norm = normalize_name(alias)
                if norm == ing.normalized_name:
                    continue
                IngredientAlias.objects.update_or_create(normalized_alias=norm, defaults={"alias": alias, "ingredient": ing})
            result[key] = ing
        return result

    def _seed_restrictions(self):
        for order, (code, name, kind, desc, allergens, origins) in enumerate(data.RESTRICTIONS):
            DietaryRestriction.objects.update_or_create(
                code=code,
                defaults=dict(name=name, kind=kind, description=desc, forbidden_allergens=allergens,
                              forbidden_origins=origins, sort_order=order),
            )

    def _seed_recipes(self, ingredients):
        for r in data.RECIPES:
            recipe, _ = Recipe.objects.update_or_create(
                slug=r["slug"],
                defaults=dict(
                    name=r["name"], description=r["description"], instructions=r["steps"],
                    prep_time=r["prep"], cook_time=r["cook"], servings=r["servings"],
                    difficulty=r["difficulty"], category=r["category"], tags=r.get("tags", []),
                    provenance="curated", source_name=data.SOURCE, is_verified=True, owner=None,
                ),
            )
            recipe.ingredients.all().delete()
            RecipeIngredient.objects.bulk_create([
                RecipeIngredient(
                    recipe=recipe, ingredient=ingredients[key],
                    quantity=Decimal(str(qty)) if qty is not None else None,
                    unit=unit, note=note, is_optional=optional, order=i,
                )
                for i, (key, qty, unit, note, optional) in enumerate(r["ingredients"])
            ])

    def _seed_substitutions(self, ingredients):
        for key, sub, ratio, note in data.SUBSTITUTIONS:
            IngredientSubstitution.objects.update_or_create(
                ingredient=ingredients[key], substitute=ingredients[sub],
                defaults={"ratio": Decimal(str(ratio)), "note": note},
            )

    def _seed_demo_user(self, ingredients):
        from apps.accounts.models import User
        from apps.pantry.models import UserIngredient

        user = User.objects.filter(email="demo@smartrecipe.local").first()
        if not user:
            user = User.objects.create_user("demo@smartrecipe.local", "SmartRecipe2026!", name="Олена")
        pantry = [("chicken", 500, "g"), ("rice", 1, "kg"), ("carrot", 3, "pcs"), ("eggs", 10, "pcs"),
                  ("onion", 4, "pcs"), ("garlic", 8, "pcs"), ("sunflower_oil", 1, "l"), ("salt", 500, "g"),
                  ("potato", 2, "kg"), ("tomato", 3, "pcs"), ("buckwheat", 500, "g")]
        for key, qty, unit in pantry:
            UserIngredient.objects.update_or_create(
                user=user, ingredient=ingredients[key], defaults={"quantity": Decimal(qty), "unit": unit}
            )
        self.stdout.write("Demo user: demo@smartrecipe.local / SmartRecipe2026!")
