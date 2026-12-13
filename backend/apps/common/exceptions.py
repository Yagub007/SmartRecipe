"""Uniform API error format: {"detail": "...", "errors": {...}} with Ukrainian messages."""
from rest_framework import exceptions, status
from rest_framework.views import exception_handler as drf_exception_handler

MESSAGES = {
    exceptions.NotAuthenticated: "Потрібна авторизація.",
    exceptions.AuthenticationFailed: "Сесія недійсна. Увійдіть знову.",
    exceptions.PermissionDenied: "Недостатньо прав для цієї дії.",
    exceptions.NotFound: "Не знайдено.",
    exceptions.MethodNotAllowed: "Метод не підтримується.",
    exceptions.Throttled: "Забагато запитів. Спробуйте трохи пізніше.",
}


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, exceptions.ValidationError):
        data = response.data
        detail = "Перевірте введені дані."
        if isinstance(data, dict) and "non_field_errors" in data:
            detail = str(data["non_field_errors"][0])
        elif isinstance(data, list) and data:
            detail = str(data[0])
        response.data = {"detail": detail, "errors": data if isinstance(data, dict) else {}}
        return response
    for exc_type, message in MESSAGES.items():
        if isinstance(exc, exc_type):
            if response.status_code == status.HTTP_401_UNAUTHORIZED:
                response.data = {"detail": message, "code": "not_authenticated"}
            else:
                response.data = {"detail": message}
            break
    return response
