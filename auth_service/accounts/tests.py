import hashlib
from datetime import timedelta

import jwt
from ca_auth.tokens import BRAND_EDITOR, REVIEW_WRITER, read_claims, verify_token
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import RefreshToken, Role, User


def _generate_key_pair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return private_pem, public_pem


PRIVATE_KEY, PUBLIC_KEY = _generate_key_pair()
PASSWORD = "correct-horse-battery"


@override_settings(AUTH_PRIVATE_KEY=PRIVATE_KEY)
class TokenEndpointTests(APITestCase):
    def setUp(self):
        self.editor = User.objects.create_user(
            id=1, username="admin", password=PASSWORD, role=Role.BRAND_EDITOR
        )

    def login(self, username="admin", password=PASSWORD):
        return self.client.post(
            reverse("login"), {"username": username, "password": password}, format="json"
        )

    def refresh(self, refresh_token):
        return self.client.post(reverse("token-refresh"), {"refresh": refresh_token}, format="json")

    def test_login_with_valid_credentials_returns_access_and_refresh(self):
        response = self.login()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"access", "refresh"})

    def test_login_with_wrong_password_returns_401(self):
        response = self.login(password="wrong")

        self.assertEqual(response.status_code, 401)

    def test_login_for_inactive_user_returns_401(self):
        self.editor.is_active = False
        self.editor.save()

        response = self.login()

        self.assertEqual(response.status_code, 401)

    def test_access_token_claims_match_the_contract(self):
        before = timezone.now()
        access = self.login().data["access"]

        payload = verify_token(access, PUBLIC_KEY)
        claims = read_claims(payload)

        self.assertEqual(set(payload), {"sub", "roles", "schema_version", "exp"})
        self.assertEqual(payload["sub"], "1")
        self.assertEqual(payload["roles"], [BRAND_EDITOR])
        self.assertEqual(payload["schema_version"], 1)
        lifetime = payload["exp"] - before.timestamp()
        self.assertAlmostEqual(lifetime, timedelta(minutes=5).total_seconds(), delta=5)
        self.assertEqual(claims.user_id, 1)

    def test_access_token_is_rs256(self):
        access = self.login().data["access"]

        self.assertEqual(jwt.get_unverified_header(access)["alg"], "RS256")

    def test_refresh_returns_new_access_token(self):
        refresh_token = self.login().data["refresh"]

        response = self.refresh(refresh_token)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(read_claims(verify_token(response.data["access"], PUBLIC_KEY)).user_id, 1)

    def test_refresh_after_logout_returns_401(self):
        refresh_token = self.login().data["refresh"]

        logout = self.client.post(reverse("logout"), {"refresh": refresh_token}, format="json")

        self.assertEqual(logout.status_code, 204)
        self.assertEqual(self.refresh(refresh_token).status_code, 401)

    def test_logout_with_unknown_refresh_token_returns_204(self):
        response = self.client.post(reverse("logout"), {"refresh": "not-a-token"}, format="json")

        self.assertEqual(response.status_code, 204)

    def test_expired_refresh_token_returns_401(self):
        refresh_token = self.login().data["refresh"]
        RefreshToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))

        self.assertEqual(self.refresh(refresh_token).status_code, 401)

    def test_refresh_for_deactivated_user_returns_401(self):
        refresh_token = self.login().data["refresh"]
        self.editor.is_active = False
        self.editor.save()

        self.assertEqual(self.refresh(refresh_token).status_code, 401)

    def test_refresh_after_demotion_mints_review_writer_token(self):
        refresh_token = self.login().data["refresh"]
        self.editor.role = Role.REVIEW_WRITER
        self.editor.save()

        access = self.refresh(refresh_token).data["access"]

        self.assertEqual(read_claims(verify_token(access, PUBLIC_KEY)).roles, {REVIEW_WRITER})

    def test_refresh_token_is_stored_only_as_hash(self):
        refresh_token = self.login().data["refresh"]

        stored = RefreshToken.objects.get()

        self.assertNotEqual(stored.token_hash, refresh_token)
        self.assertEqual(stored.token_hash, hashlib.sha256(refresh_token.encode()).hexdigest())
