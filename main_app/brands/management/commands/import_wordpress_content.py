import json
import re
from datetime import UTC, datetime
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from brands.models import Brand, Industry, Review

PARAGRAPH = re.compile(r"<p>(.*?)</p>", re.DOTALL)


class InvalidRow(Exception):
    pass


def plain_text(html):
    """WordPress bodies are <p> blocks only. Keep the text, with a blank line between paragraphs."""
    paragraphs = [paragraph.strip() for paragraph in PARAGRAPH.findall(html)]
    return "\n\n".join(paragraphs) if paragraphs else html.strip()


def optional_int(value):
    return int(value) if value else None


def describe(error):
    if isinstance(error, ValidationError):
        return "; ".join(
            f"{field}: {' '.join(messages)}" for field, messages in error.message_dict.items()
        )
    if isinstance(error, KeyError):
        return f"missing {error.args[0]}"
    return str(error)


class Command(BaseCommand):
    help = (
        "Create industries, brands, and reviews from content.json, keeping their WordPress ids. "
        "A row that already exists is left unchanged. A row that fails validation is skipped "
        "and reported."
    )

    def handle(self, *args, **options):
        content = self.read_export()

        with transaction.atomic():
            counts = [
                ("industries", self.import_rows(content["industries"], Industry, self.create_industry)),
                ("brands", self.import_rows(content["brands"], Brand, self.create_brand)),
                ("reviews", self.import_rows(content["reviews"], Review, self.create_review)),
            ]

        for name, (created, skipped, invalid) in counts:
            self.stdout.write(f"{name}: created {created}, skipped {skipped}, invalid {invalid}")

    def read_export(self):
        path = Path(settings.WP_EXPORT_DIR) / "content.json"
        if not path.exists():
            raise CommandError(
                f"{path} not found. Run `docker compose --profile import run --rm wp_export` first."
            )
        return json.loads(path.read_text())

    def import_rows(self, rows, model, create):
        existing_ids = set(
            model.objects.filter(id__in=[row["id"] for row in rows]).values_list("id", flat=True)
        )
        created = skipped = invalid = 0
        for row in rows:
            if row["id"] in existing_ids:
                skipped += 1
                continue
            try:
                create(row)
            except (InvalidRow, ValidationError, KeyError, ValueError) as error:
                label = model._meta.verbose_name
                self.stderr.write(f"skipped {label} {row['id']} ({row.get('slug')}): {describe(error)}")
                invalid += 1
                continue
            created += 1
        return created, skipped, invalid

    def create_industry(self, row):
        industry = Industry(id=row["id"], name=row["name"], slug=row["slug"])
        industry.full_clean()
        industry.save()

    def create_brand(self, row):
        industry_ids = row["industry_ids"]
        missing = set(industry_ids) - set(
            Industry.objects.filter(id__in=industry_ids).values_list("id", flat=True)
        )
        if missing:
            raise InvalidRow(f"industries {sorted(missing)} were not imported")

        meta = row["meta"]
        brand = Brand(
            id=row["id"],
            name=row["title"],
            slug=row["slug"],
            body=plain_text(row["content"]),
            website_url=meta.get("website_url", ""),
            founded_year=optional_int(meta.get("founded_year")),
            headquarters=meta.get("headquarters", ""),
        )
        brand.full_clean()
        brand.save()
        brand.industries.set(industry_ids)

    def create_review(self, row):
        meta = row["meta"]
        brand_id = int(meta["brand"])
        if not Brand.objects.filter(id=brand_id).exists():
            raise InvalidRow(f"brand {brand_id} was not imported")
        if row["author_id"] < 1:
            raise InvalidRow(f"author {row['author_id']} is not a WordPress user")

        review = Review(
            id=row["id"],
            brand_id=brand_id,
            title=row["title"],
            slug=row["slug"],
            body=plain_text(row["content"]),
            rating=int(meta["rating"]),
            reviewer_name=meta.get("reviewer_name", ""),
            reviewer_location=meta.get("reviewer_location", ""),
            auth_user_id=row["author_id"],
            # WordPress's post_date_gmt has no offset. It is UTC.
            created_at=datetime.fromisoformat(row["date_gmt"]).replace(tzinfo=UTC),
        )
        review.full_clean()
        review.save()
