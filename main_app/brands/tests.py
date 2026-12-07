import json
import tempfile
from datetime import UTC, datetime, timedelta
from io import StringIO
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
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


def words(count, prefix="word"):
    return " ".join(f"{prefix}{number}" for number in range(count))


class BrandListApiTests(TestCase):
    url = "/api/v1/brands/"

    def make_brand(self, slug, ratings=(), industries=(), id=None):
        brand = Brand.objects.create(id=id, name=slug.title(), slug=slug, body=words(30))
        brand.industries.set(industries)
        for number, rating in enumerate(ratings):
            self.make_review(brand, f"{slug}-review-{number}", rating)
        return brand

    def make_review(self, brand, slug, rating, created_at=None, **fields):
        return Review.objects.create(
            brand=brand,
            title="A review",
            slug=slug,
            body=fields.pop("body", "Good."),
            rating=rating,
            auth_user_id=2,
            created_at=created_at or datetime(2026, 5, 19, 20, 29, tzinfo=UTC),
            **fields,
        )

    def slugs(self, query=""):
        return [card["slug"] for card in self.client.get(self.url + query).json()["results"]]

    def test_brand_card_matches_the_contract(self):
        insurance = Industry.objects.create(name="Insurance", slug="insurance")
        brand = self.make_brand("acme", industries=[insurance])
        self.make_review(brand, "top", 5, body=words(30, "great"), reviewer_name="Sarah K.")
        self.make_review(brand, "second", 4)
        self.make_review(brand, "third", 4)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "count": 1,
                "next": None,
                "previous": None,
                "results": [
                    {
                        "name": "Acme",
                        "slug": "acme",
                        "industry": [{"slug": "insurance", "name": "Insurance"}],
                        "average_rating": 4.33,
                        "review_count": 3,
                        "short_description": words(22) + "…",
                        "top_review": {
                            "snippet": words(24, "great") + "…",
                            "rating": 5,
                            "reviewer_name": "Sarah K.",
                            "slug": "top",
                        },
                    }
                ],
            },
        )

    def test_top_review_is_highest_rating_then_newest_then_highest_id(self):
        brand = self.make_brand("acme")
        newest = datetime(2026, 5, 19, 20, 30, tzinfo=UTC)
        self.make_review(brand, "newest-four", 4, created_at=datetime(2026, 5, 19, 20, 31, tzinfo=UTC))
        self.make_review(brand, "older-five", 5, created_at=datetime(2026, 5, 19, 20, 29, tzinfo=UTC))
        self.make_review(brand, "newest-five-higher-id", 5, created_at=newest, id=200)
        self.make_review(brand, "newest-five-lower-id", 5, created_at=newest, id=100)

        card = self.client.get(self.url).json()["results"][0]

        self.assertEqual(card["top_review"]["slug"], "newest-five-higher-id")

    def test_brand_without_reviews_has_null_average_and_sorts_last(self):
        self.make_brand("unrated")
        self.make_brand("low", ratings=[1])
        self.make_brand("high", ratings=[5])

        cards = self.client.get(self.url).json()["results"]

        self.assertEqual([card["slug"] for card in cards], ["high", "low", "unrated"])
        self.assertIsNone(cards[2]["average_rating"])
        self.assertEqual(cards[2]["review_count"], 0)
        self.assertIsNone(cards[2]["top_review"])
        self.assertEqual(self.slugs("?ordering=average_rating"), ["low", "high", "unrated"])

    def test_same_mean_and_count_is_ordered_by_id(self):
        self.make_brand("created-first-higher-id", ratings=[4, 4], id=20)
        self.make_brand("created-second-lower-id", ratings=[5, 3], id=10)

        self.assertEqual(self.slugs(), ["created-second-lower-id", "created-first-higher-id"])

    def test_review_count_ordering_breaks_ties_by_average_then_id(self):
        self.make_brand("one-review", ratings=[5])
        self.make_brand("two-reviews-tie-higher-id", ratings=[4, 4], id=30)
        self.make_brand("two-reviews-tie-lower-id", ratings=[5, 3], id=20)
        self.make_brand("two-reviews-higher-average", ratings=[5, 5])

        self.assertEqual(
            self.slugs("?ordering=-review_count"),
            ["two-reviews-higher-average", "two-reviews-tie-lower-id", "two-reviews-tie-higher-id", "one-review"],
        )
        self.assertEqual(self.slugs("?ordering=review_count")[0], "one-review")

    def test_page_size_below_row_count_returns_every_brand_once(self):
        for slug in ("first", "second", "third"):
            self.make_brand(slug, ratings=[4])

        seen = []
        next_url = self.url + "?page_size=2"
        while next_url:
            body = self.client.get(next_url).json()
            self.assertLessEqual(len(body["results"]), 2)
            seen += [card["slug"] for card in body["results"]]
            next_url = body["next"]

        self.assertEqual(sorted(seen), ["first", "second", "third"])

    def test_industry_filter_matches_any_and_counts_reviews_once(self):
        insurance = Industry.objects.create(name="Insurance", slug="insurance")
        finance = Industry.objects.create(name="Finance", slug="finance")
        retail = Industry.objects.create(name="Retail", slug="retail")
        self.make_brand("bank-and-insurer", ratings=[5, 3], industries=[insurance, finance])
        self.make_brand("shop", ratings=[4], industries=[retail])

        cards = self.client.get(self.url + "?industry=insurance&industry=finance").json()["results"]

        self.assertEqual([card["slug"] for card in cards], ["bank-and-insurer"])
        self.assertEqual(cards[0]["review_count"], 2)

    def test_unversioned_brands_url_returns_the_v1_body(self):
        self.make_brand("acme", ratings=[5, 4])

        self.assertEqual(self.client.get("/api/brands/").json(), self.client.get(self.url).json())

    def test_industries_lists_every_industry_unpaginated(self):
        Industry.objects.create(name="Retail", slug="retail")
        Industry.objects.create(name="Finance", slug="finance")

        response = self.client.get("/api/v1/industries/")

        self.assertEqual(
            response.json(),
            [{"slug": "finance", "name": "Finance"}, {"slug": "retail", "name": "Retail"}],
        )


def generate_rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def public_pem(private_key):
    return private_key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode()


class BrandEditApiTests(TestCase):
    url = "/api/v1/brands/acme/"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.signing_key = generate_rsa_key()
        cls.enterClassContext(override_settings(CA_AUTH_PUBLIC_KEY=public_pem(cls.signing_key)))

    def setUp(self):
        self.brand = Brand.objects.create(name="Acme", slug="acme", body=words(30), short_description="Old text.")
        Review.objects.create(
            brand=self.brand, title="A review", slug="good", body="Good.", rating=4, auth_user_id=2
        )

    def token(self, roles, key=None, expires_in=timedelta(minutes=15)):
        claims = {
            "sub": "1",
            "roles": roles,
            "schema_version": 1,
            "exp": datetime.now(UTC) + expires_in,
        }
        return jwt.encode(claims, key or self.signing_key, algorithm="RS256")

    def patch(self, data, token=None, url=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return self.client.patch(url or self.url, data, content_type="application/json", headers=headers)

    def test_brand_editor_can_patch_short_description(self):
        response = self.patch({"short_description": "New text."}, self.token(["brand-editor"]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["short_description"], "New text.")
        self.assertEqual(response.json()["average_rating"], 4.0)
        self.brand.refresh_from_db()
        self.assertEqual(self.brand.short_description, "New text.")

    def test_review_writer_patch_returns_403(self):
        response = self.patch({"short_description": "New text."}, self.token(["review-writer"]))

        self.assertEqual(response.status_code, 403)
        self.brand.refresh_from_db()
        self.assertEqual(self.brand.short_description, "Old text.")

    def test_patch_without_token_returns_401(self):
        response = self.patch({"short_description": "New text."})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_patch_with_invalid_token_returns_401(self):
        tokens = {
            "signed by another key": self.token(["brand-editor"], key=generate_rsa_key()),
            "expired": self.token(["brand-editor"], expires_in=timedelta(minutes=-1)),
            "garbage": "not-a-token",
        }
        for case, token in tokens.items():
            with self.subTest(case):
                response = self.patch({"short_description": "New text."}, token)

                self.assertEqual(response.status_code, 401)

        self.brand.refresh_from_db()
        self.assertEqual(self.brand.short_description, "Old text.")

    def test_get_brand_without_token_succeeds(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["slug"], "acme")

    def test_short_description_over_300_characters_returns_400(self):
        response = self.patch({"short_description": "x" * 301}, self.token(["brand-editor"]))

        self.assertEqual(response.status_code, 400)
        self.assertIn("short_description", response.json())

    def test_blank_short_description_falls_back_to_the_body(self):
        response = self.patch({"short_description": ""}, self.token(["brand-editor"]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["short_description"], words(22) + "…")

    def test_unversioned_brand_url_serves_the_same_view(self):
        response = self.patch({"short_description": "New text."}, self.token(["brand-editor"]), url="/api/brands/acme/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/brands/acme/").json(), self.client.get(self.url).json())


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
