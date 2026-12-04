from django.contrib.auth import authenticate
from rest_framework import serializers, status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .tokens import (
    find_active_refresh_token,
    issue_refresh_token,
    mint_access_token,
    revoke_refresh_token,
)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()


class RefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField()


# These views have no authenticator, so DRF would turn AuthenticationFailed into 403.
# They return 401 directly instead.
def _unauthorized(detail):
    return Response({"detail": detail}, status=status.HTTP_401_UNAUTHORIZED)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    user = authenticate(request, **serializer.validated_data)
    if user is None:
        return _unauthorized("Invalid username or password.")

    return Response({"access": mint_access_token(user), "refresh": issue_refresh_token(user)})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def refresh(request):
    serializer = RefreshSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    refresh_token = find_active_refresh_token(serializer.validated_data["refresh"])
    if refresh_token is None:
        return _unauthorized("Invalid or expired refresh token.")

    return Response({"access": mint_access_token(refresh_token.user)})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def logout(request):
    serializer = RefreshSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    revoke_refresh_token(serializer.validated_data["refresh"])
    return Response(status=status.HTTP_204_NO_CONTENT)
