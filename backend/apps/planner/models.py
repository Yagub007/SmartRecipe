"""Weekly meal plan: one recipe per (user, day, meal slot)."""
from django.conf import settings
from django.db import models


class MealSlot(models.TextChoices):
    BREAKFAST = "breakfast", "Сніданок"
    LUNCH = "lunch", "Обід"
    DINNER = "dinner", "Вечеря"
    SNACK = "snack", "Перекус"


SLOT_ORDER = {slot.value: i for i, slot in enumerate(MealSlot)}


class MealPlanEntry(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="meal_plan")
    date = models.DateField()
    meal = models.CharField(max_length=10, choices=MealSlot.choices)
    recipe = models.ForeignKey("catalog.Recipe", on_delete=models.CASCADE, related_name="+")
    servings = models.PositiveSmallIntegerField(default=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "id"]
        constraints = [models.UniqueConstraint(fields=["user", "date", "meal"], name="uniq_meal_slot")]
        indexes = [models.Index(fields=["user", "date"])]

    def __str__(self):
        return f"{self.user_id} {self.date} {self.meal}: {self.recipe_id}"
