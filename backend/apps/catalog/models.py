"""Ingredient, allergen, dietary-restriction and recipe catalog models."""
from django.conf import settings
from django.db import models

from .normalization import normalize_name
from .units import Unit


class IngredientCategory(models.TextChoices):
    VEGETABLES = "vegetables", "Овочі"
    FRUITS = "fruits", "Фрукти"
    GREENS = "greens", "Зелень"
    MEAT = "meat", "М'ясо"
    FISH = "fish", "Риба та морепродукти"
    DAIRY = "dairy", "Молочні продукти"
    EGGS = "eggs", "Яйця"
    GRAINS = "grains", "Крупи та макарони"
    LEGUMES = "legumes", "Бобові"
    BAKERY = "bakery", "Борошно та випічка"
    NUTS = "nuts", "Горіхи та насіння"
    OILS = "oils", "Олії та жири"
    SPICES = "spices", "Спеції"
    SAUCES = "sauces", "Соуси та консерви"
    SWEETS = "sweets", "Солодке"
    OTHER = "other", "Інше"


class AnimalOrigin(models.TextChoices):
    NONE = "none", "Рослинне / мінеральне"
    MEAT = "meat", "М'ясо"
    FISH = "fish", "Риба"
    SEAFOOD = "seafood", "Морепродукти"
    DAIRY = "dairy", "Молочне"
    EGG = "egg", "Яйця"
    HONEY = "honey", "Мед"
    OTHER = "other", "Інше тваринне"


class Allergen(models.TextChoices):
    GLUTEN = "gluten", "Глютен"
    MILK = "milk", "Молоко (білок)"
    LACTOSE = "lactose", "Лактоза"
    EGGS = "eggs", "Яйця"
    TREE_NUTS = "tree_nuts", "Горіхи"
    PEANUTS = "peanuts", "Арахіс"
    SOY = "soy", "Соя"
    FISH = "fish", "Риба"
    CRUSTACEANS = "crustaceans", "Ракоподібні"
    SESAME = "sesame", "Кунжут"
    MUSTARD = "mustard", "Гірчиця"
    CELERY = "celery", "Селера"


class AllergenPresence(models.TextChoices):
    CONTAINS = "contains", "Містить"
    MAY_CONTAIN = "may_contain", "Може містити сліди"


class Ingredient(models.Model):
    name = models.CharField(max_length=120, unique=True)
    normalized_name = models.CharField(max_length=120, unique=True, db_index=True, editable=False)
    category = models.CharField(max_length=20, choices=IngredientCategory.choices, default=IngredientCategory.OTHER)
    default_unit = models.CharField(max_length=8, choices=Unit.choices, default=Unit.G)
    animal_origin = models.CharField(max_length=10, choices=AnimalOrigin.choices, default=AnimalOrigin.NONE)
    # False means we do not have reliable composition data (e.g. store bread, mayonnaise):
    # the safety layer then treats the ingredient as "unverified" for allergen restrictions.
    allergen_info_verified = models.BooleanField(default=True)
    grams_per_piece = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    density_g_per_ml = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    # Only for things like tap water that are reasonable to assume.
    assumed_available = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        self.normalized_name = normalize_name(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class IngredientAlias(models.Model):
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="aliases")
    alias = models.CharField(max_length=120)
    normalized_alias = models.CharField(max_length=120, unique=True, db_index=True, editable=False)

    class Meta:
        ordering = ["alias"]

    def save(self, *args, **kwargs):
        self.normalized_alias = normalize_name(self.alias)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.alias} → {self.ingredient.name}"


class IngredientAllergen(models.Model):
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="allergens")
    allergen = models.CharField(max_length=16, choices=Allergen.choices)
    presence = models.CharField(max_length=12, choices=AllergenPresence.choices, default=AllergenPresence.CONTAINS)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["ingredient", "allergen"], name="uniq_ingredient_allergen")]

    def __str__(self):
        return f"{self.ingredient.name}: {self.allergen} ({self.presence})"


class IngredientSubstitution(models.Model):
    """Curated «чим замінити» knowledge base. A substitute is only ever OFFERED after it passes
    ``dietary.evaluate`` for the current user (see ``substitutions.py``)."""

    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="substitutions")
    substitute = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="substitute_for")
    ratio = models.DecimalField(max_digits=5, decimal_places=2, default=1,
                                help_text="кількість замінника на 1 одиницю оригіналу")
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["ingredient__name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["ingredient", "substitute"], name="uniq_substitution"),
            models.CheckConstraint(condition=~models.Q(ingredient=models.F("substitute")), name="substitute_differs"),
        ]

    def __str__(self):
        return f"{self.ingredient.name} → {self.substitute.name}"


class RestrictionKind(models.TextChoices):
    DIET = "diet", "Дієта / вподобання"
    INTOLERANCE = "intolerance", "Непереносимість"
    ALLERGY = "allergy", "Алергія"


class DietaryRestriction(models.Model):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=12, choices=RestrictionKind.choices)
    description = models.CharField(max_length=255, blank=True)
    forbidden_allergens = models.JSONField(default=list, blank=True)
    forbidden_origins = models.JSONField(default=list, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


class RecipeCategory(models.TextChoices):
    BREAKFAST = "breakfast", "Сніданок"
    MAIN = "main", "Основна страва"
    SOUP = "soup", "Суп"
    SALAD = "salad", "Салат"
    SIDE = "side", "Гарнір"
    SNACK = "snack", "Закуска"
    DESSERT = "dessert", "Десерт"


class Difficulty(models.TextChoices):
    EASY = "easy", "Легко"
    MEDIUM = "medium", "Середньо"
    HARD = "hard", "Складно"


class Provenance(models.TextChoices):
    CURATED = "curated", "Кураторська добірка"
    LLM_GENERATED = "llm_generated", "Згенеровано ШІ"
    USER = "user", "Додано користувачем"


class Recipe(models.Model):
    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    description = models.TextField(blank=True)
    instructions = models.JSONField(default=list)  # list[str] — ordered steps
    prep_time = models.PositiveSmallIntegerField(help_text="хвилини")
    cook_time = models.PositiveSmallIntegerField(help_text="хвилини")
    servings = models.PositiveSmallIntegerField(default=2)
    difficulty = models.CharField(max_length=8, choices=Difficulty.choices, default=Difficulty.EASY)
    category = models.CharField(max_length=12, choices=RecipeCategory.choices)
    tags = models.JSONField(default=list, blank=True)
    image_url = models.URLField(blank=True)
    nutrition = models.JSONField(null=True, blank=True)
    nutrition_verified = models.BooleanField(default=False)
    provenance = models.CharField(max_length=16, choices=Provenance.choices, default=Provenance.CURATED)
    source_name = models.CharField(max_length=200, blank=True)
    source_url = models.URLField(blank=True)
    # Only curated, human-checked recipes are verified catalog entries.
    is_verified = models.BooleanField(default=False)
    # Private recipes (e.g. saved LLM suggestions) belong to a single user.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="own_recipes"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["category"]), models.Index(fields=["is_verified", "owner"])]

    @property
    def total_time(self) -> int:
        return self.prep_time + self.cook_time

    def __str__(self):
        return self.name


class RecipeIngredient(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="ingredients")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="recipe_usages")
    quantity = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)  # null = «за смаком»
    unit = models.CharField(max_length=8, choices=Unit.choices, null=True, blank=True)
    note = models.CharField(max_length=120, blank=True)
    is_optional = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.recipe.name}: {self.ingredient.name}"


class FavoriteRecipe(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites")
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="favorited_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "recipe"], name="uniq_favorite")]


class InteractionKind(models.TextChoices):
    VIEW = "view", "Перегляд"
    COOKED = "cooked", "Приготовано"
    FAVORITE = "favorite", "Додано в збережені"
    DISMISS = "dismiss", "Не цікаво"


class RecipeInteraction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recipe_interactions")
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="interactions")
    kind = models.CharField(max_length=10, choices=InteractionKind.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "kind"])]
