from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Brand, Review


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
