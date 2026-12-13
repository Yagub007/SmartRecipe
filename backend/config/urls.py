from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts import views as accounts
from apps.catalog import views as catalog
from apps.pantry import views as pantry
from apps.planner import views as planner
from apps.recommendations import views as recs

router = DefaultRouter(trailing_slash=True)
router.register("pantry", pantry.PantryViewSet, basename="pantry")
router.register("shopping-list", pantry.ShoppingListViewSet, basename="shopping-list")
router.register("users/exclusions", accounts.ExclusionViewSet, basename="exclusions")

api = [
    path("health/", catalog.HealthView.as_view()),
    path("auth/register/", accounts.RegisterView.as_view(), name="register"),
    path("auth/login/", accounts.LoginView.as_view(), name="login"),
    path("auth/refresh/", accounts.RefreshView.as_view(), name="refresh"),
    path("auth/logout/", accounts.LogoutView.as_view(), name="logout"),
    path("users/me/", accounts.MeView.as_view(), name="me"),
    path("users/restrictions/", accounts.UserRestrictionsView.as_view(), name="user-restrictions"),
    path("restrictions/", accounts.RestrictionListView.as_view(), name="restrictions"),
    path("ingredients/", catalog.IngredientListView.as_view(), name="ingredients"),
    path("recipes/", catalog.RecipeListView.as_view(), name="recipes"),
    path("recipes/categories/", catalog.RecipeCategoriesView.as_view(), name="recipe-categories"),
    path("recipes/<int:pk>/", catalog.RecipeDetailView.as_view(), name="recipe-detail"),
    path("recipes/<int:pk>/interactions/", catalog.RecipeInteractionView.as_view(), name="recipe-interactions"),
    path("recipes/<int:pk>/similar/", catalog.RecipeSimilarView.as_view(), name="recipe-similar"),
    path("recipes/<int:pk>/substitutions/", catalog.RecipeSubstitutionsView.as_view(), name="recipe-substitutions"),
    path("ingredients/<int:pk>/substitutes/", catalog.IngredientSubstitutesView.as_view(), name="ingredient-substitutes"),
    path("favorites/", catalog.FavoriteListView.as_view(), name="favorites"),
    path("favorites/<int:recipe_id>/", catalog.FavoriteDetailView.as_view(), name="favorite-detail"),
    path("recommendations/", recs.RecommendationView.as_view(), name="recommendations"),
    path("recommendations/llm-status/", recs.LLMStatusView.as_view(), name="recommendations-llm-status"),
    path("recommendations/featured/", recs.FeaturedView.as_view(), name="recommendations-featured"),
    path("recommendations/ml-metrics/", recs.MLMetricsView.as_view(), name="recommendations-ml-metrics"),
    path("recommendations/history/", recs.HistoryView.as_view(), name="recommendations-history"),
    path("recommendations/<int:pk>/", recs.HistoryDetailView.as_view(), name="recommendation-detail"),
    path("recommendations/<int:pk>/save-generated/", recs.SaveGeneratedView.as_view(), name="save-generated"),
    path("meal-plan/", planner.MealPlanView.as_view(), name="meal-plan"),
    path("meal-plan/entries/", planner.MealPlanEntryCreateView.as_view(), name="meal-plan-entries"),
    path("meal-plan/entries/<int:pk>/", planner.MealPlanEntryDetailView.as_view(), name="meal-plan-entry"),
    path("meal-plan/generate/", planner.MealPlanGenerateView.as_view(), name="meal-plan-generate"),
    path("meal-plan/shopping-list/", planner.MealPlanShoppingListView.as_view(), name="meal-plan-shopping-list"),
    path("", include(router.urls)),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include(api)),
]
