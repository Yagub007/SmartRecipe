from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.catalog.models import Ingredient
from apps.catalog.units import ConversionError, Unit
from apps.recommendations.engine import candidate_from_recipe, evaluate_candidate, load_user_context, recipe_queryset_for

from .models import ShoppingListItem, UserIngredient
from .serializers import PantryItemSerializer, ShoppingItemSerializer
from .services import add_to_pantry, add_to_shopping_list


class PantryViewSet(viewsets.ModelViewSet):
    serializer_class = PantryItemSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        qs = UserIngredient.objects.filter(user=self.request.user).select_related("ingredient")
        if category := self.request.query_params.get("category"):
            qs = qs.filter(ingredient__category=category)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            item, merged = add_to_pantry(request.user, d["ingredient"], d["quantity"], d["unit"],
                                         d.get("expires_at"), d.get("note", ""))
        except ConversionError:
            return Response({"detail": "Цей продукт уже є у вашій кухні в іншій одиниці виміру, яку неможливо надійно перерахувати.",
                             "errors": {"unit": ["Несумісна одиниця виміру."]}}, status=status.HTTP_400_BAD_REQUEST)
        data = self.get_serializer(item).data
        data["merged"] = merged
        return Response(data, status=status.HTTP_200_OK if merged else status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"])
    def stats(self, request):
        items = list(self.get_queryset())
        today = date.today()
        soon = today + timedelta(days=3)
        by_category = Counter(i.ingredient.get_category_display() for i in items)
        expiring = [i for i in items if i.expires_at and today <= i.expires_at <= soon]
        expired = [i for i in items if i.expires_at and i.expires_at < today]
        return Response({
            "total": len(items),
            "categories": [{"label": k, "count": v} for k, v in by_category.most_common()],
            "expiring_soon": PantryItemSerializer(expiring, many=True).data,
            "expired_count": len(expired),
        })


class ShoppingListViewSet(viewsets.ModelViewSet):
    serializer_class = ShoppingItemSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return ShoppingListItem.objects.filter(user=self.request.user).select_related("ingredient")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        item, merged = add_to_shopping_list(request.user, ingredient=d.get("ingredient"), name=d.get("name", ""),
                                            quantity=d.get("quantity"), unit=d.get("unit"))
        data = self.get_serializer(item).data
        data["merged"] = merged
        return Response(data, status=status.HTTP_200_OK if merged else status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="from-recipe")
    @transaction.atomic
    def from_recipe(self, request):
        """Add missing ingredients of a catalog recipe ({recipe_id, servings?}) or of a generated
        recipe ({items: [{ingredient_id?, name, quantity?, unit?}], source_label})."""
        added, merged = [], 0
        if request.data.get("recipe_id") is not None:
            recipe = get_object_or_404(recipe_queryset_for(request.user), pk=request.data.get("recipe_id"))
            servings = request.data.get("servings")
            try:
                servings = int(servings) if servings else None
            except (TypeError, ValueError):
                raise serializers.ValidationError({"servings": "Має бути числом."})
            ctx = load_user_context(request.user)
            ev = evaluate_candidate(candidate_from_recipe(recipe), ctx, servings=servings)
            ingredient_map = {i.id: i for i in Ingredient.objects.filter(
                id__in=[s.required.ingredient_id for s in ev.availability.missing if s.required.ingredient_id])}
            for s in ev.availability.missing:
                ing = ingredient_map.get(s.required.ingredient_id)
                item, was_merged = add_to_shopping_list(
                    request.user, ingredient=ing, name=s.required.name, quantity=s.missing_quantity,
                    unit=s.required.unit if s.missing_quantity is not None else None,
                    source_recipe=recipe, source_label=recipe.name)
                merged += was_merged
                added.append(item)
        else:
            items = request.data.get("items")
            if not isinstance(items, list) or not items or len(items) > 40:
                return Response({"detail": "Передайте recipe_id або список items."}, status=status.HTTP_400_BAD_REQUEST)
            label = str(request.data.get("source_label", ""))[:160]
            for raw in items:
                ser = ShoppingItemSerializer(data=raw)
                ser.is_valid(raise_exception=True)
                d = ser.validated_data
                item, was_merged = add_to_shopping_list(request.user, ingredient=d.get("ingredient"), name=d.get("name", ""),
                                                        quantity=d.get("quantity"), unit=d.get("unit"), source_label=label)
                merged += was_merged
                added.append(item)
        return Response({"added": len(added) - merged, "merged": merged,
                         "items": ShoppingItemSerializer(added, many=True).data}, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="clear-purchased")
    def clear_purchased(self, request):
        deleted, _ = self.get_queryset().filter(is_purchased=True).delete()
        return Response({"deleted": deleted})

    @action(detail=False, methods=["post"], url_path="move-to-pantry")
    @transaction.atomic
    def move_to_pantry(self, request):
        """Move purchased items that map to a known ingredient (with quantity) into the pantry."""
        moved, skipped = 0, []
        for item in self.get_queryset().filter(is_purchased=True):
            if not item.ingredient or item.quantity is None or not item.unit:
                skipped.append(item.name)
                continue
            try:
                add_to_pantry(request.user, item.ingredient, item.quantity, item.unit)
            except ConversionError:
                skipped.append(item.name)
                continue
            item.delete()
            moved += 1
        return Response({"moved": moved, "skipped": skipped})
