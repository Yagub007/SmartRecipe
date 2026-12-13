"""Weekly meal planner API. Every query is scoped to request.user; recipes must be visible to the user and
must pass the dietary hard filter (catalog.dietary) before they can be planned."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Ingredient
from apps.catalog.views import recipe_card
from apps.pantry.services import add_to_shopping_list
from apps.recommendations.engine import candidate_from_recipe, evaluate_candidate, load_user_context, recipe_queryset_for

from .models import SLOT_ORDER, MealPlanEntry, MealSlot
from .services import WEEKDAYS, aggregate_shopping_list, generate_week, parse_week, week_entries


class EntryInputSerializer(serializers.Serializer):
    date = serializers.DateField(error_messages={"invalid": "Дата має бути у форматі РРРР-ММ-ДД.", "required": "Вкажіть дату."})
    meal = serializers.ChoiceField(choices=MealSlot.choices, error_messages={"invalid_choice": "Невідомий прийом їжі."})
    recipe_id = serializers.IntegerField(error_messages={"required": "Оберіть рецепт."})
    servings = serializers.IntegerField(min_value=1, max_value=20, required=False,
                                        error_messages={"min_value": "Від 1 до 20 порцій.", "max_value": "Від 1 до 20 порцій."})


class EntryUpdateSerializer(serializers.Serializer):
    servings = serializers.IntegerField(min_value=1, max_value=20, required=False,
                                        error_messages={"min_value": "Від 1 до 20 порцій.", "max_value": "Від 1 до 20 порцій."})
    recipe_id = serializers.IntegerField(required=False)


class GenerateSerializer(serializers.Serializer):
    week = serializers.DateField(required=False)
    meals = serializers.ListField(child=serializers.ChoiceField(choices=MealSlot.choices), required=False,
                                  min_length=1, max_length=4)
    servings = serializers.IntegerField(min_value=1, max_value=20, required=False)
    replace = serializers.BooleanField(default=False)


def _checked_recipe(user, recipe_id, ctx):
    recipe = recipe_queryset_for(user).filter(pk=recipe_id).first()
    if not recipe:
        raise serializers.ValidationError({"recipe_id": "Рецепт не знайдено."})
    ev = evaluate_candidate(candidate_from_recipe(recipe), ctx)
    if ev.verdict.blocks_recommendation:
        issue = (ev.verdict.violations or ev.verdict.uncertainties)[0]
        raise serializers.ValidationError({"recipe_id": f"Рецепт не відповідає вашим обмеженням: {issue.message}"})
    return recipe


def _serialize_week(user, monday) -> dict:
    ctx = load_user_context(user)
    entries = sorted(week_entries(user, monday).prefetch_related("recipe__ingredients__ingredient__allergens"),
                     key=lambda e: (e.date, SLOT_ORDER[e.meal]))
    by_key = {}
    for e in entries:
        ev = evaluate_candidate(candidate_from_recipe(e.recipe), ctx, servings=e.servings)
        by_key[(e.date, e.meal)] = {
            "id": e.id, "date": e.date, "meal": e.meal, "meal_label": MealSlot(e.meal).label, "servings": e.servings,
            "recipe": recipe_card(ev, ctx.favorites),
            # restrictions may have changed after planning: say so instead of silently keeping the dish
            "conflict": ev.verdict.blocks_recommendation,
        }
    days = []
    for offset in range(7):
        d = monday + timedelta(days=offset)
        days.append({"date": d, "weekday": WEEKDAYS[offset],
                     "meals": [by_key.get((d, slot.value)) for slot in MealSlot]})
    return {
        "week_start": monday, "week_end": monday + timedelta(days=6),
        "slots": [{"code": s.value, "label": s.label} for s in MealSlot],
        "days": days, "entry_count": len(entries),
    }


class MealPlanView(APIView):
    """GET /api/meal-plan/?week=YYYY-MM-DD — the week (Mon–Sun) containing that date.
    DELETE /api/meal-plan/?week=… — clear that week."""

    def get(self, request):
        return Response(_serialize_week(request.user, parse_week(request.query_params.get("week"))))

    def delete(self, request):
        monday = parse_week(request.query_params.get("week"))
        deleted, _ = week_entries(request.user, monday).delete()
        return Response({"deleted": deleted})


class MealPlanEntryCreateView(APIView):
    """POST /api/meal-plan/entries/ {date, meal, recipe_id, servings?} — puts a recipe into a slot (replaces it)."""

    def post(self, request):
        ser = EntryInputSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        ctx = load_user_context(request.user)
        recipe = _checked_recipe(request.user, d["recipe_id"], ctx)
        entry, created = MealPlanEntry.objects.update_or_create(
            user=request.user, date=d["date"], meal=d["meal"],
            defaults={"recipe": recipe, "servings": d.get("servings") or request.user.default_servings or recipe.servings},
        )
        return Response({"id": entry.id, "date": entry.date, "meal": entry.meal, "recipe_id": recipe.id, "servings": entry.servings},
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class MealPlanEntryDetailView(APIView):
    def patch(self, request, pk: int):
        entry = get_object_or_404(MealPlanEntry, pk=pk, user=request.user)
        ser = EntryUpdateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        if "recipe_id" in d:
            entry.recipe = _checked_recipe(request.user, d["recipe_id"], load_user_context(request.user))
        if "servings" in d:
            entry.servings = d["servings"]
        entry.save()
        return Response({"id": entry.id, "date": entry.date, "meal": entry.meal, "recipe_id": entry.recipe_id, "servings": entry.servings})

    def delete(self, request, pk: int):
        entry = get_object_or_404(MealPlanEntry, pk=pk, user=request.user)
        entry.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MealPlanGenerateView(APIView):
    """POST /api/meal-plan/generate/ {week?, meals?: ["breakfast","lunch","dinner"], servings?, replace?}"""

    @transaction.atomic
    def post(self, request):
        ser = GenerateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        monday = parse_week(d["week"].isoformat() if d.get("week") else None)
        meals = list(dict.fromkeys(d.get("meals") or [MealSlot.BREAKFAST, MealSlot.LUNCH, MealSlot.DINNER]))
        res = generate_week(request.user, monday, meals, servings=d.get("servings"), replace=d["replace"])
        label = ("Підібрано власною ML-моделлю з урахуванням вашої історії; обмеження перевірено детерміновано."
                 if res.ranking == "ml" else "Підібрано базовим алгоритмом SmartRecipe; обмеження перевірено детерміновано.")
        return Response({**_serialize_week(request.user, monday), "created": len(res.created), "skipped": res.skipped,
                         "ranking": {"source": res.ranking, "label": label}},
                        status=status.HTTP_201_CREATED)


class MealPlanShoppingListView(APIView):
    """GET  /api/meal-plan/shopping-list/?week=… — combined list for the week (minus the pantry).
    POST /api/meal-plan/shopping-list/ {week} — adds everything still to buy to the persistent shopping list."""

    def get(self, request):
        monday = parse_week(request.query_params.get("week"))
        entries = list(week_entries(request.user, monday))
        items = aggregate_shopping_list(request.user, entries)
        return Response({"week_start": monday, "week_end": monday + timedelta(days=6), "recipe_count": len(entries),
                         "to_buy_count": sum(1 for i in items if i["status"] in ("buy", "partial")), "items": items})

    @transaction.atomic
    def post(self, request):
        monday = parse_week(request.data.get("week"))
        entries = list(week_entries(request.user, monday))
        if not entries:
            return Response({"detail": "План на цей тиждень порожній."}, status=status.HTTP_400_BAD_REQUEST)
        items = aggregate_shopping_list(request.user, entries)
        label = f"План {monday:%d.%m}–{monday + timedelta(days=6):%d.%m}"
        ingredients = {i.id: i for i in Ingredient.objects.filter(id__in=[i["ingredient_id"] for i in items])}
        added = merged = 0
        for item in items:
            if item["status"] not in ("buy", "partial"):
                continue
            qty = item["to_buy"]
            _, was_merged = add_to_shopping_list(
                request.user, ingredient=ingredients.get(item["ingredient_id"]), name=item["name"],
                quantity=round(Decimal(str(qty)), 2) if qty is not None else None,
                unit=item["unit"] if qty is not None else None, source_label=label)
            merged += was_merged
            added += not was_merged
        return Response({"added": added, "merged": merged}, status=status.HTTP_201_CREATED)
