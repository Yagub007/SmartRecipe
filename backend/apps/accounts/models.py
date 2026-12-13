"""Custom user (email login) and per-user dietary settings."""
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, name="", **extra):
        if not email:
            raise ValueError("Email is required")
        user = self.model(email=self.normalize_email(email).lower(), name=name, **extra)
        user.set_password(password)  # PBKDF2 (Django default) — never stored in plain text
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, name="Admin", **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(email, password, name, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=80)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    preferred_cooking_time = models.PositiveSmallIntegerField(null=True, blank=True, help_text="хвилини")
    default_servings = models.PositiveSmallIntegerField(default=2)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    def __str__(self):
        return self.email


class UserDietaryRestriction(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="dietary_restrictions")
    restriction = models.ForeignKey("catalog.DietaryRestriction", on_delete=models.CASCADE, related_name="users")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "restriction"], name="uniq_user_restriction")]


class ExclusionReason(models.TextChoices):
    ALLERGY = "allergy", "Алергія"
    DISLIKE = "dislike", "Не люблю"


class UserIngredientExclusion(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="ingredient_exclusions")
    ingredient = models.ForeignKey("catalog.Ingredient", on_delete=models.CASCADE, related_name="+")
    reason = models.CharField(max_length=10, choices=ExclusionReason.choices, default=ExclusionReason.DISLIKE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["ingredient__name"]
        constraints = [models.UniqueConstraint(fields=["user", "ingredient"], name="uniq_user_exclusion")]
