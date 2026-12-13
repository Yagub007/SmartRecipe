"""Shared Django settings for SmartRecipe."""
from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-dev-key-change-me")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "apps.accounts",
    "apps.catalog",
    "apps.pantry",
    "apps.recommendations",
    "apps.planner",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db("DATABASE_URL", default="postgres://localhost:5432/smartrecipe"),
}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "uk"
TIME_ZONE = "Europe/Kyiv"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ("rest_framework_simplejwt.authentication.JWTAuthentication",),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.DefaultPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_CLASSES": ("rest_framework.throttling.ScopedRateThrottle",),
    "DEFAULT_THROTTLE_RATES": {
        "auth": env("THROTTLE_AUTH", default="30/min"),
        "recommendations": env("THROTTLE_RECOMMENDATIONS", default="30/hour"),
    },
    "EXCEPTION_HANDLER": "apps.common.exceptions.exception_handler",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=30)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_DAYS", default=30)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "smartrecipe",
    }
}

# ---------------------------------------------------------------------------
# LLM configuration. The API key lives ONLY in the backend environment.
# ---------------------------------------------------------------------------
LLM = {
    # local = SmartRecipe's own ML models (offline, default) | openai | mock | none
    "PROVIDER": env("LLM_PROVIDER", default="local"),
    "OPENAI_API_KEY": env("OPENAI_API_KEY", default=""),
    "OPENAI_MODEL": env("OPENAI_MODEL", default="gpt-4o-mini"),
    "OPENAI_BASE_URL": env("OPENAI_BASE_URL", default="") or None,
    "TIMEOUT_SECONDS": env.float("LLM_TIMEOUT_SECONDS", default=25.0),
    "MAX_RETRIES": env.int("LLM_MAX_RETRIES", default=2),
    "CACHE_TTL_SECONDS": env.int("LLM_CACHE_TTL_SECONDS", default=3600),
}

# ---------------------------------------------------------------------------
# Own ML models (LLM_PROVIDER=local). Trained with `python manage.py train_models`.
# Without the model file the app falls back to the deterministic algorithm.
# ---------------------------------------------------------------------------
ML = {
    "MODEL_PATH": env("ML_MODEL_PATH", default=str(BASE_DIR / "ml_artifacts" / "smartrecipe_ml_v2.joblib")),
    # weight of the learned ranking in the final score (the deterministic score keeps the rest)
    "RANK_BLEND": env.float("ML_RANK_BLEND", default=0.5),
    # probability threshold of the query classifier
    "INTENT_THRESHOLD": env.float("ML_INTENT_THRESHOLD", default=0.5),
    # third-party training data (Food.com from Kaggle: RAW_recipes.csv + RAW_interactions.csv)
    "DATA_DIR": env("ML_DATA_DIR", default=str(BASE_DIR / "ml_data")),
}

# Weights of the explainable recommendation score. Only components that carry information for the
# current request are used and the weights are re-normalised over them (see recommendations/scoring.py).
RECOMMENDATION_WEIGHTS = {
    "relevance": 0.45,
    "availability": 0.30,
    "time": 0.15,
    "history": 0.05,
    "freshness": 0.05,
}
# Final ranking blend when the LLM ranking is available.
RECOMMENDATION_LLM_BLEND = 0.25
RECOMMENDATION_MAX_CANDIDATES = 8
RECOMMENDATION_MAX_RESULTS = 6

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "[{levelname}] {asctime} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "apps": {"level": env("APP_LOG_LEVEL", default="INFO")},
    },
}
