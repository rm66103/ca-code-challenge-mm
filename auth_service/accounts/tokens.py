import hashlib
import secrets
from datetime import timedelta

import jwt
from ca_auth.tokens import ALGORITHM
from django.conf import settings
from django.utils import timezone

from .models import RefreshToken

# A demoted or deactivated user keeps their old roles for at most this long (7d).
ACCESS_TOKEN_LIFETIME = timedelta(minutes=5)
REFRESH_TOKEN_LIFETIME = timedelta(days=1)
SCHEMA_VERSION = 1


def mint_access_token(user):
    payload = {
        "sub": str(user.pk),
        "roles": [user.role],
        "schema_version": SCHEMA_VERSION,
        "exp": timezone.now() + ACCESS_TOKEN_LIFETIME,
    }
    return jwt.encode(payload, settings.AUTH_PRIVATE_KEY, algorithm=ALGORITHM)


def issue_refresh_token(user):
    raw_token = secrets.token_urlsafe(32)
    RefreshToken.objects.create(
        user=user,
        token_hash=_hash(raw_token),
        expires_at=timezone.now() + REFRESH_TOKEN_LIFETIME,
    )
    return raw_token


def find_active_refresh_token(raw_token):
    return (
        RefreshToken.objects.select_related("user")
        .filter(
            token_hash=_hash(raw_token),
            revoked_at__isnull=True,
            expires_at__gt=timezone.now(),
            user__is_active=True,
        )
        .first()
    )


def revoke_refresh_token(raw_token):
    RefreshToken.objects.filter(token_hash=_hash(raw_token), revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )


def _hash(raw_token):
    return hashlib.sha256(raw_token.encode()).hexdigest()
