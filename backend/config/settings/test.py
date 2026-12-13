"""Test settings: never call a real LLM, fast hashing."""
from .base import *  # noqa: F401,F403

DEBUG = False
ALLOWED_HOSTS = ["*"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
LLM = {**LLM, "PROVIDER": "none", "OPENAI_API_KEY": "", "MAX_RETRIES": 2}  # noqa: F405
# Tests never read the developer's trained model; ML tests train their own (see tests/conftest.py).
ML = {**ML, "MODEL_PATH": str(BASE_DIR / "ml_artifacts" / "__no_model_in_tests__.joblib")}  # noqa: F405
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {"auth": "1000/min", "recommendations": "1000/min"}}  # noqa: F405
LOGGING = {"version": 1, "disable_existing_loggers": False}
