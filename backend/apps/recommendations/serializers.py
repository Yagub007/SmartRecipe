from rest_framework import serializers

from apps.catalog.models import RecipeCategory

from .models import RecommendationRequest


class RecommendationInputSerializer(serializers.Serializer):
    query = serializers.CharField(max_length=500, required=False, allow_blank=True, default="",
                                  error_messages={"max_length": "Запит занадто довгий (до 500 символів)."})
    max_time = serializers.IntegerField(required=False, allow_null=True, min_value=5, max_value=300,
                                        error_messages={"min_value": "Мінімум 5 хвилин.", "max_value": "Максимум 300 хвилин."})
    category = serializers.ChoiceField(choices=RecipeCategory.choices, required=False, allow_null=True, allow_blank=True)
    mode = serializers.ChoiceField(choices=["auto", "deterministic"], default="auto")
    allow_generation = serializers.BooleanField(default=True)
    servings = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=20)


class RecommendationHistorySerializer(serializers.ModelSerializer):
    top_results = serializers.SerializerMethodField()

    class Meta:
        model = RecommendationRequest
        fields = ["id", "query_text", "mode", "llm_status", "result_count", "duration_ms", "created_at", "top_results"]

    def get_top_results(self, obj):
        return [r.get("name") for r in (obj.response or {}).get("results", [])[:3]]
