from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class Industry(models.Model):
    """`id` is the WordPress term id."""

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)

    class Meta:
        verbose_name_plural = "industries"

    def __str__(self):
        return self.name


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

    def __str__(self):
        return self.name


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
