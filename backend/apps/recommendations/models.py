"""Audit log of recommendation requests (also powers history and saving generated ideas)."""
from django.conf import settings
from django.db import models


class RecommendationRequest(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recommendation_requests")
    query_text = models.TextField(blank=True)
    filters = models.JSONField(default=dict, blank=True)
    parsed_constraints = models.JSONField(default=dict, blank=True)
    mode = models.CharField(max_length=16, default="auto")
    llm_provider = models.CharField(max_length=40, blank=True)
    llm_model = models.CharField(max_length=80, blank=True)
    llm_status = models.CharField(max_length=24, blank=True)
    response = models.JSONField(default=dict, blank=True)
    result_count = models.PositiveSmallIntegerField(default=0)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
