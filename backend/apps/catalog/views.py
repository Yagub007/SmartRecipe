from decimal import Decimal

from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.recommendations.engine import (
    availability_summary,
    candidate_from_recipe,
    evaluate_candidate,
    load_user_context,
    recipe_queryset_for,
    serialize_evaluation,
)

from .models import FavoriteRecipe, Ingredient, InteractionKind, Recipe, RecipeCategory, RecipeInteraction
from .normalization import build_index, normalize_name
from .serializers import IngredientSerializer


class IngredientListView(generics.ListAPIView):
    """GET /api/ingredients/?search=помідори — matches names, synonyms and inflected forms."""

    serializer_class = IngredientSerializer

    def get_queryset(self):
        qs = Ingredient.objects.prefetch_related("allergens", "aliases")
        search = normalize_name(self.request.query_params.get("search", ""))
        category = self.request.query_params.get("category")
        if category:
            qs = qs.filter(category=category)
        if not search:
            return qs
        matched = qs.filter(Q(normalized_name__contains=search) | Q(aliases__normalized_alias__contains=search)).distinct()
        resolved = build_index().resolve(search)
        ids = set(matched.values_list("id", flat=True))
        if resolved:
            ids.add(resolved)
        result = list(qs.filter(id__in=ids))
        # Exact / resolved match first, then prefix matches, then the rest.
        result.sort(key=lambda i: (i.id != resolved, not i.normalized_name.startswith(search), i.name))
        return result


class RecipeCategoriesView(APIView):
    def get(self, request):
        counts = {}
        for cat in recipe_queryset_for(request.user).values_list("category", flat=True):
            counts[cat] = counts.get(cat, 0) + 1
        return Response([{"code": c, "label": label, "count": counts.get(c, 0)} for c, label in RecipeCategory.choices])


def recipe_card(ev, favorites: set[int]) -> dict:
    c = ev.candidate
    return {
        "id": c.recipe.id,
        "slug": c.recipe.slug,
        "name": c.name,
        "description": c.description,
        "category": c.category,
        "category_label": dict(RecipeCategory.choices).get(c.category, c.category),
        "difficulty": c.difficulty,
        "total_time": c.total_time,
        "servings": c.servings,
        "image_url": c.image_url or None,
        "tags": c.tags,
        "provenance": c.provenance,
        "is_verified": c.is_verified,
        "is_favorite": c.recipe.id in favorites,
        "diet": {"status": ev.verdict.status, "label": ev.verdict.as_dict()["label"]},
        # known=False when the pantry is empty: the app must not show "0/7 available" as a fact.
        "availability": availability_summary(ev),
        "score": round(ev.score.total, 1),
    }


class RecipeListView(APIView):
    """GET /api/recipes/?search=&category=&max_time=&difficulty=&compatible=1&ordering=score|time|name"""

    def get(self, request):
        p = request.query_params
        qs = recipe_queryset_for(request.user)
        if search := p.get("search", "").strip():
            norm = normalize_name(search)
            qs = qs.filter(Q(name__icontains=search) | Q(description__icontains=search)
                           | Q(ingredients__ingredient__normalized_name__contains=norm)
                           | Q(ingredients__ingredient__aliases__normalized_alias__contains=norm)).distinct()
        if category := p.get("category"):
            qs = qs.filter(category=category)
        if difficulty := p.get("difficulty"):
            qs = qs.filter(difficulty=difficulty)
        if max_time := p.get("max_time"):
            try:
                qs = qs.annotate(total=F("prep_time") + F("cook_time")).filter(total__lte=int(max_time))
            except ValueError:
                raise serializers.ValidationError({"max_time": "Має бути числом."})
        ctx = load_user_context(request.user)
        evaluations = [evaluate_candidate(candidate_from_recipe(r), ctx) for r in qs]
        if p.get("compatible") in ("1", "true"):
            evaluations = [e for e in evaluations if not e.verdict.blocks_recommendation]
        ordering = p.get("ordering", "score")
        if ordering == "time":
            evaluations.sort(key=lambda e: e.candidate.total_time)
        elif ordering == "name":
            evaluations.sort(key=lambda e: e.candidate.name)
        else:
            evaluations.sort(key=lambda e: e.score.total, reverse=True)
        cards = [recipe_card(e, ctx.favorites) for e in evaluations]
        page_size = min(int(p.get("page_size", 20) or 20), 100)
        page = max(int(p.get("page", 1) or 1), 1)
        start = (page - 1) * page_size
        return Response({
            "count": len(cards),
            "next": page + 1 if start + page_size < len(cards) else None,
            "previous": page - 1 if page > 1 else None,
            "results": cards[start : start + page_size],
        })


class RecipeDetailView(APIView):
    """GET /api/recipes/{id}/?servings=4 — full recipe with availability and dietary verification."""

    def get(self, request, pk: int):
        recipe = get_object_or_404(recipe_queryset_for(request.user), pk=pk)
        servings = request.query_params.get("servings")
        try:
            servings = int(servings) if servings else None
            if servings is not None and not 1 <= servings <= 50:
                raise ValueError
        except ValueError:
            raise serializers.ValidationError({"servings": "Кількість порцій має бути від 1 до 50."})
        ctx = load_user_context(request.user)
        ev = evaluate_candidate(candidate_from_recipe(recipe), ctx, servings=servings)
        data = serialize_evaluation(ev)
        data.update({
            "id": recipe.id,
            "base_servings": recipe.servings,
            "servings": servings or recipe.servings,
            "is_favorite": recipe.id in ctx.favorites,
            "tags": recipe.tags,
            "nutrition": recipe.nutrition if recipe.nutrition_verified else None,
            "nutrition_verified": recipe.nutrition_verified,
            "source_name": recipe.source_name,
            "source_url": recipe.source_url or None,
            "created_at": recipe.created_at,
        })
        RecipeInteraction.objects.create(user=request.user, recipe=recipe, kind=InteractionKind.VIEW)
        return Response(data)


class FavoriteListView(APIView):
    def get(self, request):
        ctx = load_user_context(request.user)
        fav_ids = list(FavoriteRecipe.objects.filter(user=request.user).values_list("recipe_id", flat=True))
        recipes = {r.id: r for r in recipe_queryset_for(request.user).filter(id__in=fav_ids)}
        search = normalize_name(request.query_params.get("search", ""))
        category = request.query_params.get("category")
        cards = []
        for rid in fav_ids:
            r = recipes.get(rid)
            if not r or (category and r.category != category) or (search and search not in normalize_name(r.name)):
                continue
            cards.append(recipe_card(evaluate_candidate(candidate_from_recipe(r), ctx), ctx.favorites))
        return Response({"count": len(cards), "results": cards})

    def post(self, request):
        recipe_id = request.data.get("recipe_id")
        recipe = recipe_queryset_for(request.user).filter(pk=recipe_id).first() if str(recipe_id).isdigit() else None
        if not recipe:
            return Response({"detail": "Рецепт не знайдено."}, status=status.HTTP_404_NOT_FOUND)
        _, created = FavoriteRecipe.objects.get_or_create(user=request.user, recipe=recipe)
        if created:
            RecipeInteraction.objects.create(user=request.user, recipe=recipe, kind=InteractionKind.FAVORITE)
        return Response({"recipe_id": recipe.id, "is_favorite": True},
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class FavoriteDetailView(APIView):
    def delete(self, request, recipe_id: int):
        deleted, _ = FavoriteRecipe.objects.filter(user=request.user, recipe_id=recipe_id).delete()
        if not deleted:
            return Response({"detail": "Рецепта немає у збережених."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RecipeInteractionView(APIView):
    """POST /api/recipes/{id}/interactions/ {"kind": "cooked" | "dismiss"}"""

    def post(self, request, pk: int):
        recipe = get_object_or_404(recipe_queryset_for(request.user), pk=pk)
        kind = request.data.get("kind")
        if kind not in (InteractionKind.COOKED, InteractionKind.DISMISS):
            return Response({"detail": "Невідомий тип дії."}, status=status.HTTP_400_BAD_REQUEST)
        RecipeInteraction.objects.create(user=request.user, recipe=recipe, kind=kind)
        return Response({"ok": True}, status=status.HTTP_201_CREATED)


class HealthView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"status": "ok"})


class RecipeSimilarView(APIView):
    """GET /api/recipes/{id}/similar/?limit=5 — content-based «схожі рецепти» (TF-IDF + cosine).
    Only recipes the user may see; recipes blocked by the user's restrictions are never returned."""

    def get(self, request, pk: int):
        from apps.recommendations.ml.similarity import similar_recipes

        visible = list(recipe_queryset_for(request.user))
        if not any(r.id == pk for r in visible):
            return Response({"detail": "Рецепт не знайдено."}, status=status.HTTP_404_NOT_FOUND)
        try:
            limit = max(1, min(int(request.query_params.get("limit", 5)), 12))
        except ValueError:
            raise serializers.ValidationError({"limit": "Має бути числом."})
        ctx = load_user_context(request.user)
        candidates = [candidate_from_recipe(r) for r in visible]
        results = []
        for cand, sim, shared in similar_recipes(pk, candidates, limit=len(candidates)):
            ev = evaluate_candidate(cand, ctx)
            if ev.verdict.blocks_recommendation:
                continue
            results.append({**recipe_card(ev, ctx.favorites), "similarity": round(sim, 3), "shared_ingredients": shared})
            if len(results) >= limit:
                break
        return Response({"method": "TF-IDF + косинусна подібність (інгредієнти, теги, категорія, назва)", "results": results})


class RecipeSubstitutionsView(APIView):
    """GET /api/recipes/{id}/substitutions/ — «чим замінити» for the recipe's ingredients. Every substitute
    is checked by catalog.dietary against the user's restrictions and exclusions."""

    def get(self, request, pk: int):
        from .substitutions import substitutions_for_recipe

        recipe = get_object_or_404(recipe_queryset_for(request.user), pk=pk)
        ctx = load_user_context(request.user)
        items = substitutions_for_recipe(candidate_from_recipe(recipe), ctx.profile, frozenset(ctx.pantry))
        return Response({"recipe_id": recipe.id, "has_restrictions": not ctx.profile.is_empty, "items": items})


class IngredientSubstitutesView(APIView):
    """GET /api/ingredients/{id}/substitutes/ — safe substitutes for one ingredient."""

    def get(self, request, pk: int):
        from apps.catalog.dietary import profile_for_user
        from apps.pantry.models import UserIngredient

        from .substitutions import safe_substitutes

        ingredient = get_object_or_404(Ingredient, pk=pk)
        pantry_ids = frozenset(UserIngredient.objects.filter(user=request.user).values_list("ingredient_id", flat=True))
        return Response({"ingredient_id": ingredient.id, "name": ingredient.name,
                         "substitutes": safe_substitutes(ingredient.id, profile_for_user(request.user), pantry_ids)})
