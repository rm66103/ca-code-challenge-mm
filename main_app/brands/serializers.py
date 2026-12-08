from django.utils.text import Truncator
from rest_framework import serializers

from .models import Brand, Industry

SHORT_DESCRIPTION_WORDS = 22
SHORT_DESCRIPTION_MAX_LENGTH = 300
TOP_REVIEW_SNIPPET_WORDS = 24


class IndustrySerializer(serializers.ModelSerializer):
    class Meta:
        model = Industry
        fields = ["slug", "name"]


class BrandCardSerializer(serializers.ModelSerializer):
    """One brand card. The brand must come from `Brand.objects.with_card_stats()`."""

    industry = IndustrySerializer(source="industries", many=True, read_only=True)
    average_rating = serializers.SerializerMethodField()
    review_count = serializers.IntegerField(read_only=True)
    short_description = serializers.SerializerMethodField()
    top_review = serializers.SerializerMethodField()

    class Meta:
        model = Brand
        fields = [
            "name",
            "slug",
            "industry",
            "average_rating",
            "review_count",
            "short_description",
            "top_review",
        ]

    def get_average_rating(self, brand):
        if brand.average_rating is None:
            return None
        return round(brand.average_rating, 2)

    def get_short_description(self, brand):
        return brand.short_description or Truncator(brand.body).words(SHORT_DESCRIPTION_WORDS)

    def get_top_review(self, brand):
        review = brand.top_review
        if review is None:
            return None
        return {
            "snippet": Truncator(review["body"]).words(TOP_REVIEW_SNIPPET_WORDS),
            "rating": review["rating"],
            "reviewer_name": review["reviewer_name"],
            "slug": review["slug"],
        }


class BrandShortDescriptionSerializer(serializers.ModelSerializer):
    """The one field a brand editor can change. Blank brings back the 22-word fallback."""

    class Meta:
        model = Brand
        fields = ["short_description"]
        extra_kwargs = {"short_description": {"allow_blank": True, "max_length": SHORT_DESCRIPTION_MAX_LENGTH}}
