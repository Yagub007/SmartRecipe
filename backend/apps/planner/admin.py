from django.contrib import admin

from .models import MealPlanEntry


@admin.register(MealPlanEntry)
class MealPlanEntryAdmin(admin.ModelAdmin):
    list_display = ("user", "date", "meal", "recipe", "servings")
    list_filter = ("meal",)
    raw_id_fields = ("user", "recipe")
