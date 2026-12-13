"""User kitchen inventory and persistent shopping list."""
from django.conf import settings
from django.db import models

from apps.catalog.units import Unit


class UserIngredient(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pantry")
    ingredient = models.ForeignKey("catalog.Ingredient", on_delete=models.PROTECT, related_name="+")
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    unit = models.CharField(max_length=8, choices=Unit.choices)
    expires_at = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["ingredient__name"]
        constraints = [models.UniqueConstraint(fields=["user", "ingredient"], name="uniq_pantry_ingredient")]


class ShoppingListItem(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="shopping_list")
    ingredient = models.ForeignKey("catalog.Ingredient", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    name = models.CharField(max_length=120)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=8, choices=Unit.choices, null=True, blank=True)
    is_purchased = models.BooleanField(default=False)
    source_recipe = models.ForeignKey("catalog.Recipe", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    source_label = models.CharField(max_length=160, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["is_purchased", "name"]
