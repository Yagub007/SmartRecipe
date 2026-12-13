import pytest

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def test_register_returns_tokens_and_hashes_password(anon):
    r = anon.post("/api/auth/register/", {"name": "Ірина", "email": "Iryna@Example.com", "password": "Борщ-з-пампушками-1"}, format="json")
    assert r.status_code == 201
    assert r.data["access"] and r.data["refresh"]
    assert r.data["user"]["email"] == "iryna@example.com"
    user = User.objects.get(email="iryna@example.com")
    assert user.password != "Борщ-з-пампушками-1" and user.password.startswith(("pbkdf2", "md5", "argon2", "bcrypt"))
    assert user.check_password("Борщ-з-пампушками-1")


def test_register_validation_messages_are_ukrainian(anon):
    r = anon.post("/api/auth/register/", {"name": "", "email": "not-an-email", "password": "123"}, format="json")
    assert r.status_code == 400
    errors = r.data["errors"]
    assert "Вкажіть імʼя." in errors["name"]
    assert "Некоректна електронна адреса." in errors["email"]


def test_register_rejects_weak_password(anon):
    r = anon.post("/api/auth/register/", {"name": "Ірина", "email": "a@b.ua", "password": "12345678"}, format="json")
    assert r.status_code == 400
    assert any("цифр" in m or "поширений" in m for m in r.data["errors"]["password"])


def test_register_duplicate_email(anon, user):
    r = anon.post("/api/auth/register/", {"name": "Олена", "email": "OLENA@example.com", "password": "Новий-пароль-2026"}, format="json")
    assert r.status_code == 400
    assert "вже існує" in r.data["errors"]["email"][0]


def test_login_success_and_failure(anon, user):
    ok = anon.post("/api/auth/login/", {"email": "olena@example.com", "password": "Smaчний-пароль-2026"}, format="json")
    assert ok.status_code == 200 and "access" in ok.data
    bad = anon.post("/api/auth/login/", {"email": "olena@example.com", "password": "wrong"}, format="json")
    assert bad.status_code == 400
    assert bad.data["detail"] == "Невірний email або пароль."


def test_refresh_rotates_and_logout_blacklists(anon, user):
    tokens = anon.post("/api/auth/login/", {"email": "olena@example.com", "password": "Smaчний-пароль-2026"}, format="json").data
    r = anon.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
    assert r.status_code == 200 and r.data["access"] and r.data["refresh"] != tokens["refresh"]
    # Old refresh token was blacklisted by rotation
    assert anon.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json").status_code == 401

    new_refresh = r.data["refresh"]
    anon.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    assert anon.post("/api/auth/logout/", {"refresh": new_refresh}, format="json").status_code == 204
    anon.credentials()
    assert anon.post("/api/auth/refresh/", {"refresh": new_refresh}, format="json").status_code == 401


def test_protected_endpoints_require_auth(anon):
    for url in ["/api/users/me/", "/api/pantry/", "/api/recipes/", "/api/favorites/", "/api/shopping-list/",
                "/api/recommendations/history/"]:
        r = anon.get(url)
        assert r.status_code == 401, url
        assert r.data["detail"] == "Потрібна авторизація."
    assert anon.post("/api/recommendations/", {"query": "суп"}, format="json").status_code == 401


def test_jwt_access_token_works(anon, user):
    tokens = anon.post("/api/auth/login/", {"email": "olena@example.com", "password": "Smaчний-пароль-2026"}, format="json").data
    anon.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    me = anon.get("/api/users/me/")
    assert me.status_code == 200 and me.data["name"] == "Олена"


def test_profile_update(client):
    r = client.patch("/api/users/me/", {"name": "Олена К.", "preferred_cooking_time": 40}, format="json")
    assert r.status_code == 200 and r.data["preferred_cooking_time"] == 40
    bad = client.patch("/api/users/me/", {"preferred_cooking_time": 1}, format="json")
    assert bad.status_code == 400
    # email is read-only
    client.patch("/api/users/me/", {"email": "hack@example.com"}, format="json")
    assert client.get("/api/users/me/").data["email"] == "olena@example.com"
