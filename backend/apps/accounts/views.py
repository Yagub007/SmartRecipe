from django.db import transaction
from rest_framework import generics, mixins, permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.catalog.models import DietaryRestriction

from .models import UserDietaryRestriction, UserIngredientExclusion
from .serializers import (
    ExclusionSerializer,
    LoginSerializer,
    RegisterSerializer,
    RestrictionSerializer,
    UserRestrictionsUpdateSerializer,
    UserSerializer,
    restrictions_payload,
    tokens_for,
)


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response({"user": UserSerializer(user).data, **tokens_for(user)}, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        return Response({"user": UserSerializer(user).data, **tokens_for(user)})


class RefreshView(TokenRefreshView):
    throttle_scope = "auth"


class LogoutView(APIView):
    def post(self, request):
        token = request.data.get("refresh")
        if token:
            try:
                rt = RefreshToken(token)
                if str(rt.get("user_id")) == str(request.user.id):
                    rt.blacklist()
            except TokenError:
                pass  # already invalid — logout is idempotent
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    http_method_names = ["get", "patch"]

    def get_object(self):
        return self.request.user


class RestrictionListView(generics.ListAPIView):
    serializer_class = RestrictionSerializer
    queryset = DietaryRestriction.objects.all()
    pagination_class = None


class UserRestrictionsView(APIView):
    def get(self, request):
        return Response(restrictions_payload(request.user))

    @transaction.atomic
    def put(self, request):
        serializer = UserRestrictionsUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        codes = serializer.validated_data["codes"]
        UserDietaryRestriction.objects.filter(user=request.user).exclude(restriction__code__in=codes).delete()
        for restriction in DietaryRestriction.objects.filter(code__in=codes):
            UserDietaryRestriction.objects.get_or_create(user=request.user, restriction=restriction)
        return Response(restrictions_payload(request.user))


class ExclusionViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin,
                       mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = ExclusionSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return UserIngredientExclusion.objects.filter(user=self.request.user).select_related("ingredient")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
