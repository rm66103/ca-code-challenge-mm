import hashlib
import json
import tempfile
from datetime import timedelta
from io import StringIO
from pathlib import Path

import jwt
from ca_auth.tokens import BRAND_EDITOR, REVIEW_WRITER, read_claims, verify_token
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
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


def wordpress_user(id, username, wp_roles):
    return {
        "id": id,
        "username": username,
        "email": f"{username}@example.com",
        "registered": "2026-05-19T20:28:55",
        "wp_roles": wp_roles,
    }


class ImportWordPressUsersTests(TestCase):
    def setUp(self):
        export_dir = tempfile.TemporaryDirectory()
        self.addCleanup(export_dir.cleanup)
        self.users_json = Path(export_dir.name) / "users.json"
        self.enterContext(override_settings(WP_EXPORT_DIR=export_dir.name))
        self.write_export(
            [
                wordpress_user(1, "admin", ["administrator"]),
                wordpress_user(2, "sarah_k", ["subscriber"]),
                wordpress_user(3, "mike_t", ["subscriber"]),
            ]
        )

    def write_export(self, rows):
        self.users_json.write_text(json.dumps(rows))

    def run_import(self):
        output = StringIO()
        call_command("import_wordpress_users", stdout=output)
        return output.getvalue().strip()

    def test_import_creates_users_with_their_wordpress_ids(self):
        output = self.run_import()

        self.assertEqual(output, "created 3, skipped 0")
        self.assertEqual(
            list(User.objects.order_by("id").values_list("id", "username")),
            [(1, "admin"), (2, "sarah_k"), (3, "mike_t")],
        )

    def test_administrator_becomes_brand_editor_and_subscriber_becomes_review_writer(self):
        self.run_import()

        self.assertEqual(User.objects.get(id=1).role, Role.BRAND_EDITOR)
        self.assertEqual(User.objects.get(id=2).role, Role.REVIEW_WRITER)

    def test_imported_users_cannot_log_in_until_a_password_is_set(self):
        self.run_import()
        sarah = User.objects.get(username="sarah_k")

        self.assertFalse(sarah.has_usable_password())

        sarah.set_password(PASSWORD)
        sarah.save()
        self.assertTrue(self.client.login(username="sarah_k", password=PASSWORD))

    def test_second_run_creates_no_users(self):
        self.run_import()

        output = self.run_import()

        self.assertEqual(output, "created 0, skipped 3")
        self.assertEqual(User.objects.count(), 3)

    def test_existing_user_keeps_role_and_password(self):
        User.objects.create_user(id=1, username="admin", password=PASSWORD, role=Role.REVIEW_WRITER)

        output = self.run_import()

        admin = User.objects.get(id=1)
        self.assertEqual(output, "created 2, skipped 1")
        self.assertEqual(admin.role, Role.REVIEW_WRITER)
        self.assertTrue(admin.check_password(PASSWORD))

    def test_unknown_wordpress_role_stops_import_and_writes_nothing(self):
        self.write_export(
            [
                wordpress_user(1, "admin", ["administrator"]),
                wordpress_user(2, "sarah_k", ["contributor"]),
            ]
        )

        with self.assertRaisesMessage(CommandError, "contributor"):
            self.run_import()

        self.assertEqual(User.objects.count(), 0)

    def test_username_taken_by_another_id_stops_import_and_writes_nothing(self):
        User.objects.create_user(id=50, username="sarah_k", password=PASSWORD)

        with self.assertRaisesMessage(CommandError, "sarah_k"):
            self.run_import()

        self.assertEqual(list(User.objects.values_list("id", flat=True)), [50])
