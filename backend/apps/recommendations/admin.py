from django.contrib import admin

from .models import RecommendationRequest


@admin.register(RecommendationRequest)
class RecommendationRequestAdmin(admin.ModelAdmin):
    list_display = ["user", "query_text", "mode", "llm_status", "result_count", "duration_ms", "created_at"]
    list_filter = ["mode", "llm_status"]
