import json

import pytest
from django.core.cache import cache
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import DietaryRestriction, Ingredient
from apps.recommendations.llm.base import LLMProvider


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    with django_db_blocker.unblock():
        call_command("seed_data", verbosity=0)


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user(db):
    return User.objects.create_user("olena@example.com", "Smaчний-пароль-2026", name="Олена")


@pytest.fixture
def other_user(db):
    return User.objects.create_user("taras@example.com", "Інший-пароль-2026", name="Тарас")


@pytest.fixture
def client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def other_client(other_user):
    c = APIClient()
    c.force_authenticate(other_user)
    return c


@pytest.fixture
def anon():
    return APIClient()


def ing(name: str) -> Ingredient:
    return Ingredient.objects.get(name=name)


def set_restrictions(user, *codes):
    from apps.accounts.models import UserDietaryRestriction

    for code in codes:
        UserDietaryRestriction.objects.create(user=user, restriction=DietaryRestriction.objects.get(code=code))


class FakeProvider(LLMProvider):
    """Scripted provider for tests. ``script`` maps task -> list of str | Exception (consumed in order)."""

    name = "fake"
    model = "fake-model"

    def __init__(self, script: dict):
        self.script = {k: list(v) for k, v in script.items()}
        self.calls: list[tuple[str, dict]] = []

    def complete_json(self, system, user, *, task):
        self.calls.append((task, user))
        queue = self.script.get(task) or []
        if not queue:
            raise AssertionError(f"unexpected LLM call for task {task}")
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)

    def count(self, task):
        return sum(1 for t, _ in self.calls if t == task)


EMPTY_PARSE = {"max_total_time_minutes": None, "meal_categories": [], "mentioned_ingredients": [],
               "excluded_ingredients": [], "dietary_exclusions": [], "servings": None, "preferences": []}


# ---------------------------------------------------------------- own ML models
@pytest.fixture(scope="session")
def ml_bundle_path(django_db_setup, django_db_blocker, tmp_path_factory):
    """A small but real model trained once per test session (deterministic seed)."""
    from apps.recommendations.ml.training import train_all

    path = tmp_path_factory.mktemp("ml") / "smartrecipe_ml_v2.joblib"
    with django_db_blocker.unblock():
        train_all(seed=7, n_augmented=900, n_users=60, sessions_per_user=3, output=path, write_datasets=False,
                  log=lambda *a: None, quick=True, use_foodcom=False)
    return path


@pytest.fixture
def ml_bundle(ml_bundle_path):
    from apps.recommendations.ml.bundle import load_bundle

    return load_bundle(ml_bundle_path)


@pytest.fixture
def ml_bundle_small_factory(tmp_path):
    from apps.recommendations.ml.training import train_all

    def make():
        bundle, _ = train_all(seed=5, n_augmented=150, n_users=8, sessions_per_user=2, output=tmp_path / "small.joblib",
                              write_datasets=False, log=lambda *a: None, quick=True, use_foodcom=False)
        return bundle

    return make


@pytest.fixture
def local_ml(settings, ml_bundle_path):
    """Switch the pipeline to the local ML provider backed by the session model."""
    from apps.recommendations.ml.bundle import clear_cache

    settings.LLM = {**settings.LLM, "PROVIDER": "local", "MAX_RETRIES": 0}
    settings.ML = {**settings.ML, "MODEL_PATH": str(ml_bundle_path)}
    clear_cache()
    yield
    clear_cache()
