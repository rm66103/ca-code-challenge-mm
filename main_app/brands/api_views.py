from django.db.models import F
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination

from .models import Brand, Industry
from .serializers import BrandCardSerializer, IndustrySerializer

# Every ordering ends with id so pages never repeat or skip a brand (4c).
# Unrated brands sort last in both directions, whatever the database's default for nulls.
BRAND_ORDERINGS = {
    "-average_rating": (F("average_rating").desc(nulls_last=True), "-review_count", "id"),
    "average_rating": (F("average_rating").asc(nulls_last=True), "-review_count", "id"),
    "-review_count": ("-review_count", F("average_rating").desc(nulls_last=True), "id"),
    "review_count": ("review_count", F("average_rating").desc(nulls_last=True), "id"),
}
DEFAULT_BRAND_ORDERING = "-average_rating"


class BrandPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class BrandListView(ListAPIView):
    """Public brand cards. `?industry=` is repeatable and matches any. `?ordering=` is whitelisted."""

    serializer_class = BrandCardSerializer
    pagination_class = BrandPagination

    def get_queryset(self):
        brands = Brand.objects.with_card_stats().prefetch_related("industries")

        industry_slugs = self.request.query_params.getlist("industry")
        if industry_slugs:
            # A subquery, not a join: joining industries would repeat each review row and inflate the count.
            brands = brands.filter(pk__in=Brand.objects.filter(industries__slug__in=industry_slugs).values("pk"))

        ordering = self.request.query_params.get("ordering")
        return brands.order_by(*BRAND_ORDERINGS.get(ordering, BRAND_ORDERINGS[DEFAULT_BRAND_ORDERING]))


class IndustryListView(ListAPIView):
    """Every industry, unpaginated, for the brand list's filter."""

    queryset = Industry.objects.order_by("name", "id")
    serializer_class = IndustrySerializer
    pagination_class = None
