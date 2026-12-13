from django.contrib.auth import authenticate, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from apps.catalog.models import DietaryRestriction, Ingredient

from .models import User, UserDietaryRestriction, UserIngredientExclusion

PASSWORD_MESSAGES = {
    "password_too_short": "Пароль має містити щонайменше 8 символів.",
    "password_too_common": "Цей пароль занадто поширений.",
    "password_entirely_numeric": "Пароль не може складатися лише з цифр.",
    "password_too_similar": "Пароль занадто схожий на ваші особисті дані.",
}


def tokens_for(user) -> dict:
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "name", "preferred_cooking_time", "default_servings", "date_joined"]
        read_only_fields = ["id", "email", "date_joined"]
        extra_kwargs = {
            "name": {"error_messages": {"blank": "Вкажіть імʼя.", "max_length": "Імʼя занадто довге."}},
        }

    def validate_preferred_cooking_time(self, value):
        if value is not None and not (5 <= value <= 300):
            raise serializers.ValidationError("Час має бути від 5 до 300 хвилин.")
        return value

    def validate_default_servings(self, value):
        if not (1 <= value <= 12):
            raise serializers.ValidationError("Кількість порцій має бути від 1 до 12.")
        return value


class RegisterSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80, error_messages={"blank": "Вкажіть імʼя.", "required": "Вкажіть імʼя."})
    email = serializers.EmailField(error_messages={"invalid": "Некоректна електронна адреса.", "blank": "Вкажіть email.", "required": "Вкажіть email."})
    password = serializers.CharField(write_only=True, error_messages={"blank": "Вкажіть пароль.", "required": "Вкажіть пароль."})

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Імʼя має містити щонайменше 2 символи.")
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Користувач з такою адресою вже існує.")
        return value

    def validate(self, attrs):
        candidate = User(email=attrs["email"], name=attrs["name"])
        try:
            password_validation.validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            messages = [PASSWORD_MESSAGES.get(e.code, "Пароль недостатньо надійний.") for e in exc.error_list]
            raise serializers.ValidationError({"password": messages})
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(validated_data["email"], validated_data["password"], name=validated_data["name"])


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(error_messages={"invalid": "Некоректна електронна адреса.", "blank": "Вкажіть email.", "required": "Вкажіть email."})
    password = serializers.CharField(write_only=True, error_messages={"blank": "Вкажіть пароль.", "required": "Вкажіть пароль."})

    def validate(self, attrs):
        user = authenticate(self.context.get("request"), email=attrs["email"].strip().lower(), password=attrs["password"])
        if not user or not user.is_active:
            raise serializers.ValidationError("Невірний email або пароль.")
        attrs["user"] = user
        return attrs


class RestrictionSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = DietaryRestriction
        fields = ["id", "code", "name", "kind", "kind_label", "description", "forbidden_allergens", "forbidden_origins"]


class UserRestrictionsUpdateSerializer(serializers.Serializer):
    codes = serializers.ListField(child=serializers.SlugField(), allow_empty=True, max_length=30)

    def validate_codes(self, codes):
        codes = list(dict.fromkeys(codes))
        found = set(DietaryRestriction.objects.filter(code__in=codes).values_list("code", flat=True))
        unknown = [c for c in codes if c not in found]
        if unknown:
            raise serializers.ValidationError(f"Невідомі обмеження: {', '.join(unknown)}")
        return codes


class ExclusionSerializer(serializers.ModelSerializer):
    ingredient_id = serializers.PrimaryKeyRelatedField(
        source="ingredient", queryset=Ingredient.objects.all(), write_only=True,
        error_messages={"does_not_exist": "Інгредієнт не знайдено.", "required": "Оберіть інгредієнт."},
    )
    ingredient = serializers.SerializerMethodField()
    reason_label = serializers.CharField(source="get_reason_display", read_only=True)

    class Meta:
        model = UserIngredientExclusion
        fields = ["id", "ingredient_id", "ingredient", "reason", "reason_label", "created_at"]
        read_only_fields = ["id", "created_at"]

    def get_ingredient(self, obj):
        return {"id": obj.ingredient_id, "name": obj.ingredient.name}

    def validate(self, attrs):
        user = self.context["request"].user
        if self.instance is None and UserIngredientExclusion.objects.filter(user=user, ingredient=attrs["ingredient"]).exists():
            raise serializers.ValidationError("Цей інгредієнт уже виключено.")
        return attrs


def restrictions_payload(user):
    return RestrictionSerializer(
        [udr.restriction for udr in UserDietaryRestriction.objects.filter(user=user).select_related("restriction")],
        many=True,
    ).data
