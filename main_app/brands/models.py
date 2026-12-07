from urllib.parse import urlsplit

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count, OuterRef, Subquery
from django.db.models.functions import JSONObject
from django.utils import timezone


class Industry(models.Model):
    """`id` is the WordPress term id."""

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)

    class Meta:
        verbose_name_plural = "industries"

    def __str__(self):
        return self.name


class BrandQuerySet(models.QuerySet):
    def with_card_stats(self):
        """Each brand's average rating, review count, and top review, computed in this query.

        The top review is the highest rating, then the newest, then the highest id. It is a dict
        with `body`, `rating`, `reviewer_name`, and `slug`. A brand with no reviews gets an
        `average_rating` of None, a `review_count` of 0, and a `top_review` of None.
        """
        top_review = (
            Review.objects.filter(brand=OuterRef("pk"))
            .order_by("-rating", "-created_at", "-id")
            .values(data=JSONObject(body="body", rating="rating", reviewer_name="reviewer_name", slug="slug"))[:1]
        )
        return self.annotate(
            average_rating=Avg("reviews__rating"),
            review_count=Count("reviews"),
            top_review=Subquery(top_review),
        )


class Brand(models.Model):
    """`id` is the WordPress post id. The average rating and review count are computed, never stored."""

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    industries = models.ManyToManyField(Industry, related_name="brands")
    body = models.TextField(help_text="Plain text. Paragraphs are separated by a blank line.")
    short_description = models.TextField(
        blank=True,
        help_text="Blank means the first 22 words of the body are shown instead.",
    )
    website_url = models.URLField(blank=True)
    founded_year = models.PositiveSmallIntegerField(null=True, blank=True)
    headquarters = models.CharField(max_length=200, blank=True)

    objects = BrandQuerySet.as_manager()

    def __str__(self):
        return self.name

    @property
    def website_host(self):
        return urlsplit(self.website_url).hostname or ""


class Review(models.Model):
    """`id` is the WordPress post id.

    `auth_user_id` is the auth service's user id. That user lives in another database,
    so nothing here can check that it exists.
    """

    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="reviews")
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    body = models.TextField(help_text="Plain text. Paragraphs are separated by a blank line.")
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    reviewer_name = models.CharField(max_length=200, blank=True)
    reviewer_location = models.CharField(max_length=200, blank=True)
    auth_user_id = models.PositiveIntegerField()
    # Not auto_now_add: the import writes WordPress's post_date here.
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="review_rating_1_to_5",
            ),
        ]

    def __str__(self):
        return self.title
