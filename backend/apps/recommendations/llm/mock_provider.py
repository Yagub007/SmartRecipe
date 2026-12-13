"""Offline demo provider. Deterministic, clearly labelled as demo in API responses.

It never runs unless LLM_PROVIDER=mock is set explicitly. It produces responses in exactly
the same JSON shape as a real model so the whole validation pipeline is exercised.
"""
from __future__ import annotations

import json

from .base import LLMProvider


class MockProvider(LLMProvider):
    name = "mock"
    model = "offline-demo"
    is_demo = True

    def complete_json(self, system: str, user: str, *, task: str) -> str:
        payload = json.loads(user)
        if task == "parse":
            return json.dumps({
                "max_total_time_minutes": None, "meal_categories": [], "mentioned_ingredients": [],
                "excluded_ingredients": [], "dietary_exclusions": [], "servings": None, "preferences": [],
            })
        ranked = []
        for pos, cand in enumerate(sorted(payload["candidates"], key=lambda c: -c["deterministic_score"])):
            have = [i["name"] for i in cand["ingredients"] if i["status"] in ("available", "assumed")]
            missing = [i["name"] for i in cand["ingredients"] if i["status"] in ("missing", "partial") and not i["optional"]]
            reason = f"Демо-режим: у вас вже є {', '.join(have[:3]) or 'частина продуктів'}"
            reason += f"; докупити: {', '.join(missing[:3])}." if missing else "; докуповувати нічого не потрібно."
            ranked.append({"recipe_id": cand["id"], "rank": pos + 1, "reason": reason, "adaptation_tips": None})
        return json.dumps({"ranked": ranked, "generated": [], "summary": "Демо-режим без реального ШІ: порядок відповідає базовому алгоритму."})
