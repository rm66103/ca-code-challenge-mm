import json
import tempfile
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from .models import Brand, Industry, Review


class ReviewModelTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(name="Acme Insurance Co.", slug="acme-insurance", body="Acme.")

    def make_review(self, slug, rating=5):
        return Review.objects.create(
            brand=self.brand,
            title="A review",
            slug=slug,
            body="Good.",
            rating=rating,
            auth_user_id=2,
        )

    def test_database_rejects_rating_outside_1_to_5(self):
        for rating in (0, 6):
            with self.subTest(rating=rating), self.assertRaises(IntegrityError), transaction.atomic():
                self.make_review(slug=f"rating-{rating}", rating=rating)

        self.assertFalse(Review.objects.exists())

    def test_51_character_wordpress_review_slug_is_valid(self):
        # SQLite does not enforce max_length, so validation is what proves the column fits.
        review = self.make_review(slug="smooth-auto-claim-after-a-parking-lot-fender-bender")

        review.full_clean()


class BrandCardStatsTests(TestCase):
    def test_with_card_stats_returns_mean_and_count(self):
        brand = Brand.objects.create(name="Acme Insurance Co.", slug="acme-insurance", body="Acme.")
        for number, rating in enumerate((5, 4, 4)):
            Review.objects.create(
                brand=brand, title="A review", slug=f"review-{number}", body="Good.", rating=rating, auth_user_id=2
            )

        brand = Brand.objects.with_card_stats().get(id=brand.id)

        self.assertAlmostEqual(brand.average_rating, 13 / 3)
        self.assertEqual(brand.review_count, 3)

    def test_brand_without_reviews_has_no_average_and_zero_count(self):
        Brand.objects.create(name="Acme Insurance Co.", slug="acme-insurance", body="Acme.")

        brand = Brand.objects.with_card_stats().get()

        self.assertIsNone(brand.average_rating)
        self.assertEqual(brand.review_count, 0)


def wordpress_brand(id, slug, industry_ids):
    return {
        "id": id,
        "title": slug.replace("-", " ").title(),
        "slug": slug,
        "content": "<p>First paragraph.</p><p>Second paragraph.</p>",
        "meta": {
            "website_url": f"https://{slug}.example.com",
            "founded_year": "1985",
            "headquarters": "Hartford, CT",
        },
        "industry_ids": industry_ids,
    }


def wordpress_review(id, slug, brand_id, rating="5"):
    return {
        "id": id,
        "title": slug.replace("-", " ").capitalize(),
        "slug": slug,
        "content": "<p>Filed the claim online — done in 10 minutes.</p>",
        "author_id": 2,
        "date_gmt": "2026-05-19T20:29:13",
        "meta": {
            "rating": rating,
            "reviewer_name": "Sarah K.",
            "reviewer_location": "Denver, CO",
            "brand": str(brand_id),
        },
    }


class ImportWordPressContentTests(TestCase):
    def setUp(self):
        export_dir = tempfile.TemporaryDirectory()
        self.addCleanup(export_dir.cleanup)
        self.content_json = Path(export_dir.name) / "content.json"
        self.enterContext(override_settings(WP_EXPORT_DIR=export_dir.name))
        self.industries = [
            {"id": 2, "name": "Insurance", "slug": "insurance"},
            {"id": 5, "name": "Finance", "slug": "finance"},
        ]
        self.brands = [
            wordpress_brand(7, "acme-insurance", [2]),
            wordpress_brand(8, "primepath-bank", [2, 5]),
        ]
        self.reviews = [
            wordpress_review(12, "smooth-auto-claim", 7),
            wordpress_review(13, "slow-home-claim", 7, rating="2"),
            wordpress_review(24, "great-checking-account", 8),
        ]

    def run_import(self):
        self.content_json.write_text(
            json.dumps({"industries": self.industries, "brands": self.brands, "reviews": self.reviews})
        )
        output, errors = StringIO(), StringIO()
        call_command("import_wordpress_content", stdout=output, stderr=errors)
        return output.getvalue().splitlines(), errors.getvalue()

    def test_import_creates_industries_brands_and_reviews_with_wordpress_ids(self):
        output, _ = self.run_import()

        self.assertEqual(
            output,
            [
                "industries: created 2, skipped 0, invalid 0",
                "brands: created 2, skipped 0, invalid 0",
                "reviews: created 3, skipped 0, invalid 0",
            ],
        )
        self.assertEqual(list(Industry.objects.order_by("id").values_list("id", flat=True)), [2, 5])
        self.assertEqual(list(Brand.objects.order_by("id").values_list("id", flat=True)), [7, 8])
        self.assertEqual(
            list(Review.objects.order_by("id").values_list("id", "brand_id")), [(12, 7), (13, 7), (24, 8)]
        )

    def test_paragraphs_become_plain_text_separated_by_a_blank_line(self):
        self.run_import()

        self.assertEqual(Brand.objects.get(id=7).body, "First paragraph.\n\nSecond paragraph.")
        self.assertEqual(Review.objects.get(id=12).body, "Filed the claim online — done in 10 minutes.")

    def test_brand_keeps_every_industry(self):
        self.run_import()

        self.assertEqual(
            sorted(Brand.objects.get(id=8).industries.values_list("slug", flat=True)),
            ["finance", "insurance"],
        )

    def test_review_created_at_is_the_wordpress_post_date(self):
        self.run_import()

        self.assertEqual(Review.objects.get(id=12).created_at, datetime(2026, 5, 19, 20, 29, 13, tzinfo=UTC))

    def test_second_run_creates_nothing(self):
        self.run_import()

        output, _ = self.run_import()

        self.assertEqual(
            output,
            [
                "industries: created 0, skipped 2, invalid 0",
                "brands: created 0, skipped 2, invalid 0",
                "reviews: created 0, skipped 3, invalid 0",
            ],
        )
        self.assertEqual(Review.objects.count(), 3)

    def test_existing_brand_keeps_editor_short_description(self):
        self.run_import()
        Brand.objects.filter(id=7).update(short_description="Edited by a brand editor.")
        self.brands[0]["meta"]["headquarters"] = "Boston, MA"

        self.run_import()

        acme = Brand.objects.get(id=7)
        self.assertEqual(acme.short_description, "Edited by a brand editor.")
        self.assertEqual(acme.headquarters, "Hartford, CT")

    def test_review_with_rating_outside_1_to_5_is_skipped_and_reported(self):
        self.reviews[1]["meta"]["rating"] = "6"

        output, errors = self.run_import()

        self.assertEqual(output[2], "reviews: created 2, skipped 0, invalid 1")
        self.assertIn("review 13 (slow-home-claim): rating", errors)
        self.assertFalse(Review.objects.filter(id=13).exists())

    def test_reviews_of_an_invalid_brand_are_skipped(self):
        self.brands[1]["meta"]["website_url"] = "not a url"

        output, errors = self.run_import()

        self.assertEqual(output[1:], ["brands: created 1, skipped 0, invalid 1", "reviews: created 2, skipped 0, invalid 1"])
        self.assertIn("brand 8 (primepath-bank): website_url", errors)
        self.assertIn("review 24 (great-checking-account): brand 8 was not imported", errors)
