from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import FavoriteRecipe, Ingredient, Provenance, Recipe, RecipeIngredient

from .models import RecommendationRequest
from .pipeline import RecommendationService
from .serializers import RecommendationHistorySerializer, RecommendationInputSerializer


class RecommendationView(APIView):
    """POST /api/recommendations/ — main LLM-assisted pipeline."""

    throttle_scope = "recommendations"

    def post(self, request):
        ser = RecommendationInputSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        result = RecommendationService(request.user).recommend(
            d.get("query", ""), max_time=d.get("max_time"), category=d.get("category") or None,
            mode=d["mode"], allow_generation=d["allow_generation"], servings=d.get("servings"),
        )
        return Response(result)


class LLMStatusView(APIView):
    """GET /api/recommendations/llm-status/ — whether AI ranking is configured (no provider call)."""

    def get(self, request):
        from .llm.factory import describe_configuration

        return Response(describe_configuration())


class FeaturedView(APIView):
    """GET /api/recommendations/featured/ — fast deterministic picks for the home screen (no LLM cost)."""

    def get(self, request):
        result = RecommendationService(request.user).recommend("", mode="deterministic", persist=False)
        return Response({"results": result["results"], "excluded_count": result["excluded"]["count"]})


class HistoryView(generics.ListAPIView):
    serializer_class = RecommendationHistorySerializer

    def get_queryset(self):
        return RecommendationRequest.objects.filter(user=self.request.user)


class HistoryDetailView(APIView):
    def get(self, request, pk: int):
        req = get_object_or_404(RecommendationRequest, pk=pk, user=request.user)
        return Response({**req.response, "request_id": req.id, "created_at": req.created_at})


class SaveGeneratedView(APIView):
    """POST /api/recommendations/{id}/save-generated/ {"key": "generated-1"}

    Saves an LLM-generated idea as a PRIVATE, UNVERIFIED recipe owned by the user (never a catalog entry)
    and adds it to favourites. Refused if any ingredient could not be resolved, because an unresolved
    ingredient cannot be checked for allergens later."""

    @transaction.atomic
    def post(self, request, pk: int):
        req = get_object_or_404(RecommendationRequest, pk=pk, user=request.user)
        key = request.data.get("key")
        item = next((r for r in req.response.get("results", []) if r.get("key") == key and r.get("source") == "generated"), None)
        if not item:
            return Response({"detail": "Згенерований рецепт не знайдено."}, status=status.HTTP_404_NOT_FOUND)
        if item.get("saved_recipe_id"):
            return Response({"recipe_id": item["saved_recipe_id"]})
        if any(i.get("ingredient_id") is None for i in item["ingredients"]):
            return Response({"detail": "Неможливо зберегти: деякі інгредієнти не розпізнано, тож їхній склад не можна перевірити."},
                            status=status.HTTP_400_BAD_REQUEST)
        ingredients = {i.id: i for i in Ingredient.objects.filter(id__in=[i["ingredient_id"] for i in item["ingredients"]])}
        base = slugify(f"ai-{request.user.id}-{req.id}-{key}") or f"ai-{req.id}"
        recipe = Recipe.objects.create(
            name=item["name"][:160], slug=base[:180], description=item.get("description", ""),
            instructions=item["steps"], prep_time=0, cook_time=item["total_time"], servings=item["servings"],
            difficulty=item["difficulty"], category=item["category"], provenance=Provenance.LLM_GENERATED,
            source_name="Згенеровано ШІ для вас (не перевірено вручну)", is_verified=False, owner=request.user,
        )
        RecipeIngredient.objects.bulk_create([
            RecipeIngredient(recipe=recipe, ingredient=ingredients[i["ingredient_id"]],
                             quantity=Decimal(str(i["quantity"])) if i["quantity"] is not None else None,
                             unit=i["unit"] if i["quantity"] is not None else None, order=n)
            for n, i in enumerate(item["ingredients"])
        ])
        FavoriteRecipe.objects.get_or_create(user=request.user, recipe=recipe)
        item["saved_recipe_id"] = recipe.id
        req.save(update_fields=["response"])
        return Response({"recipe_id": recipe.id}, status=status.HTTP_201_CREATED)


class MLMetricsView(APIView):
    """GET /api/recommendations/ml-metrics/ — metrics of the trained local models (for the «Аналітика ML» screen)."""

    def get(self, request):
        from .ml.bundle import ModelUnavailable, load_bundle

        try:
            bundle = load_bundle()
        except ModelUnavailable as exc:
            return Response({"available": False, "reason": exc.reason,
                             "message": "Моделі ще не натреновано. Виконайте: python manage.py train_models"})
        m = bundle["metrics"]
        hw, aug = m["intent"]["test_handwritten"], m["intent"]["test_augmented"]

        def intent_rows(block):
            return [{"group": g, "rules_f1": block["rules"][g]["micro_f1"], "ml_f1": block["ml"][g]["micro_f1"],
                     "union_f1": block["rules+ml"][g]["micro_f1"]} for g in ("categories", "diets", "prefs")]

        ranker = m["ranker"]["test"]
        return Response({
            "available": True,
            "model_id": m["model_id"],
            "created_at": m["created_at"],
            "training_seconds": m["training_seconds"],
            "intent": {
                "dataset": m["intent"]["dataset"],
                "handwritten": intent_rows(hw),
                "augmented": intent_rows(aug),
                "time_accuracy": {"rules": hw["rules"]["time_accuracy"], "ml": hw["ml"]["time_accuracy"]},
                "servings_accuracy": {"rules": hw["rules"]["servings_accuracy"], "ml": hw["ml"]["servings_accuracy"]},
            },
            "ranker": {
                "dataset": m["ranker"]["dataset"],
                "subsets": {name: ranker[name] for name in ("all", "with_history", "cold_start", "production_top8") if name in ranker},
                "feature_importances": m["ranker"]["feature_importances"][:8],
                "params": m["ranker"].get("params"),
                "tuning": ({k: v for k, v in m["ranker"]["tuning"].items() if k != "table"} | {"top": m["ranker"]["tuning"]["table"][:5]}
                           if m["ranker"].get("tuning") else None),
                "real": ({"source": {k: real["source"][k] for k in ("name", "citation", "url", "ratings", "recipes")},
                          "train_users": real["train_users"], "test_users": real["test_users"],
                          "test_sessions": real["test_sessions"], "results": real["test"]["all"]}
                         if (real := m["ranker"].get("real")) else None),
            },
            "mode": m.get("mode", "quick"),
            "stages_seconds": m.get("stages_seconds", {}),
            "intent_tuning": {g: {k: v for k, v in t.items() if k != "table"} for g, t in m["intent"].get("tuning", {}).items()},
        })
