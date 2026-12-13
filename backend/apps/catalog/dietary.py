"""Deterministic dietary & allergen safety evaluation.

This module is the single authority on whether a recipe is compatible with a user's
restrictions. The LLM is never consulted for safety. Verdicts:

* ``incompatible`` – a hard violation (forbidden allergen, forbidden animal origin,
  or an ingredient the user explicitly excluded);
* ``unverified``   – no violation found, but some relevant information is missing or
  uncertain (unknown ingredient, incomplete allergen data, "may contain" traces);
* ``compatible``   – every ingredient is known, its allergen data is verified, and no
  rule is broken.

Safety is never inferred from a recipe's title or description — only from the
explicit ingredient → allergen / origin relationships stored in the database.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Allergen, AnimalOrigin, RestrictionKind

ALLERGEN_LABELS = dict(Allergen.choices)
ORIGIN_LABELS = dict(AnimalOrigin.choices)

# Four clearly distinct states (the old "Без обмежень" badge was ambiguous: it could be read as
# "this recipe has no restrictions" or "safe for everyone").
STATUS_LABELS = {
    "compatible": "Відповідає вашим обмеженням",       # every ingredient checked against validated rules
    "unverified": "Безпечність не вдалося перевірити",  # unknown ingredient, incomplete data or "may contain"
    "incompatible": "Містить виключені інгредієнти",    # hard violation
    "no_restrictions": "Обмеження не вказані",          # the user has not specified any restrictions
}


@dataclass(frozen=True)
class RestrictionRule:
    code: str
    name: str
    kind: str  # diet | intolerance | allergy
    forbidden_allergens: frozenset[str] = frozenset()
    forbidden_origins: frozenset[str] = frozenset()

    @property
    def is_allergy(self) -> bool:
        return self.kind == RestrictionKind.ALLERGY


@dataclass
class DietProfile:
    rules: list[RestrictionRule] = field(default_factory=list)
    # ingredient_id -> reason ("allergy" | "dislike")
    excluded_ingredients: dict[int, str] = field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        return not self.rules and not self.excluded_ingredients

    @property
    def has_allergies(self) -> bool:
        return any(r.is_allergy for r in self.rules) or "allergy" in self.excluded_ingredients.values()

    def with_extra_rules(self, extra: list[RestrictionRule], extra_exclusions: dict[int, str] | None = None) -> "DietProfile":
        excluded = dict(self.excluded_ingredients)
        for ing_id, reason in (extra_exclusions or {}).items():
            excluded.setdefault(ing_id, reason)
        codes = {r.code for r in self.rules}
        return DietProfile(rules=self.rules + [r for r in extra if r.code not in codes], excluded_ingredients=excluded)


@dataclass(frozen=True)
class IngredientFacts:
    """Composition facts for one recipe ingredient. ``ingredient_id=None`` = unknown ingredient."""

    name: str
    ingredient_id: int | None = None
    animal_origin: str | None = None
    allergens: dict[str, str] = field(default_factory=dict)  # allergen -> contains|may_contain
    allergen_info_verified: bool = False


@dataclass
class DietIssue:
    ingredient: str
    restriction: str
    severity: str  # violation | uncertain
    is_allergy: bool
    message: str

    def as_dict(self) -> dict:
        return {
            "ingredient": self.ingredient,
            "restriction": self.restriction,
            "severity": self.severity,
            "is_allergy": self.is_allergy,
            "message": self.message,
        }


@dataclass
class DietVerdict:
    status: str
    issues: list[DietIssue] = field(default_factory=list)

    @property
    def violations(self) -> list[DietIssue]:
        return [i for i in self.issues if i.severity == "violation"]

    @property
    def uncertainties(self) -> list[DietIssue]:
        return [i for i in self.issues if i.severity == "uncertain"]

    @property
    def blocks_recommendation(self) -> bool:
        """Hard constraint: never recommend violations, nor allergy-relevant uncertainty."""
        if self.status == "incompatible":
            return True
        return any(i.is_allergy for i in self.uncertainties)

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "label": STATUS_LABELS[self.status],
            "is_safe_for_allergies": self.status == "compatible",
            "issues": [i.as_dict() for i in self.issues],
        }


def evaluate(ingredients: list[IngredientFacts], profile: DietProfile) -> DietVerdict:
    issues: list[DietIssue] = []

    for ing in ingredients:
        if ing.ingredient_id is None:
            # Unknown ingredient: we cannot verify anything about it.
            issues.append(
                DietIssue(
                    ingredient=ing.name,
                    restriction="Склад",
                    severity="uncertain",
                    is_allergy=profile.has_allergies,
                    message=f"Інгредієнт «{ing.name}» відсутній у базі — його склад не перевірено.",
                )
            )
            continue

        reason = profile.excluded_ingredients.get(ing.ingredient_id)
        if reason:
            issues.append(
                DietIssue(
                    ingredient=ing.name,
                    restriction="Виключений інгредієнт",
                    severity="violation",
                    is_allergy=reason == "allergy",
                    message=f"«{ing.name}» є у вашому списку виключених інгредієнтів.",
                )
            )

        for rule in profile.rules:
            if ing.animal_origin and ing.animal_origin in rule.forbidden_origins:
                issues.append(
                    DietIssue(
                        ingredient=ing.name,
                        restriction=rule.name,
                        severity="violation",
                        is_allergy=rule.is_allergy,
                        message=f"«{ing.name}» ({ORIGIN_LABELS.get(ing.animal_origin, ing.animal_origin).lower()}) не відповідає обмеженню «{rule.name}».",
                    )
                )
            for allergen in sorted(rule.forbidden_allergens):
                presence = ing.allergens.get(allergen)
                label = ALLERGEN_LABELS.get(allergen, allergen)
                if presence == "contains":
                    issues.append(
                        DietIssue(
                            ingredient=ing.name,
                            restriction=rule.name,
                            severity="violation",
                            is_allergy=rule.is_allergy,
                            message=f"«{ing.name}» містить алерген: {label.lower()}.",
                        )
                    )
                elif presence == "may_contain":
                    issues.append(
                        DietIssue(
                            ingredient=ing.name,
                            restriction=rule.name,
                            severity="uncertain",
                            is_allergy=rule.is_allergy,
                            message=f"«{ing.name}» може містити сліди: {label.lower()}.",
                        )
                    )
            if rule.forbidden_allergens and not ing.allergen_info_verified:
                issues.append(
                    DietIssue(
                        ingredient=ing.name,
                        restriction=rule.name,
                        severity="uncertain",
                        is_allergy=rule.is_allergy,
                        message=f"Дані про алергени для «{ing.name}» неповні (склад залежить від виробника).",
                    )
                )

    # Deduplicate identical messages (e.g. vegan + lactose-free both flag milk).
    seen: set[tuple[str, str]] = set()
    unique: list[DietIssue] = []
    for issue in issues:
        key = (issue.message, issue.severity)
        if key in seen:
            # keep the strictest is_allergy flag
            for u in unique:
                if (u.message, u.severity) == key and issue.is_allergy:
                    u.is_allergy = True
            continue
        seen.add(key)
        unique.append(issue)

    if any(i.severity == "violation" for i in unique):
        status = "incompatible"
    elif any(i.severity == "uncertain" for i in unique):
        status = "unverified"
    elif profile.is_empty:
        status = "no_restrictions"
    else:
        status = "compatible"
    return DietVerdict(status=status, issues=unique)


# ---------------------------------------------------------------------------
# ORM adapters
# ---------------------------------------------------------------------------
def rule_from_model(restriction) -> RestrictionRule:
    return RestrictionRule(
        code=restriction.code,
        name=restriction.name,
        kind=restriction.kind,
        forbidden_allergens=frozenset(restriction.forbidden_allergens or []),
        forbidden_origins=frozenset(restriction.forbidden_origins or []),
    )


def profile_for_user(user) -> DietProfile:
    from apps.accounts.models import UserDietaryRestriction, UserIngredientExclusion

    rules = [
        rule_from_model(udr.restriction)
        for udr in UserDietaryRestriction.objects.filter(user=user).select_related("restriction")
    ]
    excluded = dict(UserIngredientExclusion.objects.filter(user=user).values_list("ingredient_id", "reason"))
    return DietProfile(rules=rules, excluded_ingredients=excluded)


def facts_for_ingredient(ingredient) -> IngredientFacts:
    """Requires ``allergens`` to be prefetched for efficiency."""
    return IngredientFacts(
        name=ingredient.name,
        ingredient_id=ingredient.id,
        animal_origin=ingredient.animal_origin,
        allergens={a.allergen: a.presence for a in ingredient.allergens.all()},
        allergen_info_verified=ingredient.allergen_info_verified,
    )
