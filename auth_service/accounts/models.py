from ca_auth.tokens import BRAND_EDITOR, REVIEW_WRITER
from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.TextChoices):
    BRAND_EDITOR = BRAND_EDITOR, "Brand editor"
    REVIEW_WRITER = REVIEW_WRITER, "Review writer"


class User(AbstractUser):
    """`id` is the WordPress user id. Imported accounts keep theirs; new accounts continue the sequence."""

    role = models.CharField(max_length=32, choices=Role.choices, default=Role.REVIEW_WRITER)


class RefreshToken(models.Model):
    """Only the SHA-256 of the token is stored. The raw value is given to the client once."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="refresh_tokens")
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
