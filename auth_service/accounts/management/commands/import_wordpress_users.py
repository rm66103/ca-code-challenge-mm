import json
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Role, User

# 7g: the WordPress administrator edits brands, and the subscribers wrote the reviews.
ROLE_BY_WORDPRESS_ROLE = {
    "administrator": Role.BRAND_EDITOR,
    "subscriber": Role.REVIEW_WRITER,
}


class Command(BaseCommand):
    help = (
        "Create the WordPress accounts from users.json, keeping their WordPress ids. "
        "A user that already exists is left unchanged. Imported users have no usable "
        "password until one is set with changepassword."
    )

    def handle(self, *args, **options):
        rows = self.read_export()
        created = skipped = 0

        with transaction.atomic():
            for row in rows:
                if User.objects.filter(id=row["id"]).exists():
                    skipped += 1
                    continue
                self.create_user(row)
                created += 1

        self.stdout.write(f"created {created}, skipped {skipped}")

    def read_export(self):
        path = Path(settings.WP_EXPORT_DIR) / "users.json"
        if not path.exists():
            raise CommandError(
                f"{path} not found. Run `docker compose --profile import run --rm wp_export` first."
            )
        return json.loads(path.read_text())

    def create_user(self, row):
        username = row.get("username")
        if not username:
            raise CommandError(f"WordPress user {row['id']} has no username.")

        wordpress_roles = row.get("wp_roles", [])
        if len(wordpress_roles) != 1 or wordpress_roles[0] not in ROLE_BY_WORDPRESS_ROLE:
            raise CommandError(
                f"WordPress user {row['id']} ({username}) has roles {wordpress_roles}. "
                f"Expected exactly one of {sorted(ROLE_BY_WORDPRESS_ROLE)}."
            )

        if User.objects.filter(username=username).exists():
            raise CommandError(
                f"WordPress user {row['id']}: username {username!r} belongs to another user."
            )

        user = User(
            id=row["id"],
            username=username,
            email=row.get("email", ""),
            # WordPress stores user_registered in UTC.
            date_joined=datetime.fromisoformat(row["registered"]).replace(tzinfo=timezone.utc),
            role=ROLE_BY_WORDPRESS_ROLE[wordpress_roles[0]],
        )
        user.set_unusable_password()
        user.save()
