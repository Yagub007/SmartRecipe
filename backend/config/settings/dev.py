"""Development settings: permissive hosts so a phone on the same Wi-Fi can connect."""
from .base import *  # noqa: F401,F403
from .base import env

DEBUG = env.bool("DJANGO_DEBUG", default=True)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["*"])
CORS_ALLOW_ALL_ORIGINS = True
LOGGING["root"]["level"] = "INFO"  # noqa: F405
