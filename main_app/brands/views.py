from django.shortcuts import get_object_or_404, render
from django.views.generic import ListView

from .models import Brand, Review

NEWEST_FIRST = ("-created_at", "-id")


def home(request):
    recent_reviews = Review.objects.select_related("brand").order_by(*NEWEST_FIRST)[:6]
    return render(request, "brands/home.html", {"recent_reviews": recent_reviews})


def brand_list(request):
    # The React <BrandList /> mounts here and reads the brand API. Nothing is rendered server-side.
    return render(request, "brands/brand_list.html")


def brand_detail(request, slug):
    brand = get_object_or_404(Brand.objects.with_card_stats().prefetch_related("industries"), slug=slug)
    reviews = brand.reviews.order_by(*NEWEST_FIRST)
    return render(request, "brands/brand_detail.html", {"brand": brand, "reviews": reviews})


def review_detail(request, slug):
    review = get_object_or_404(Review.objects.select_related("brand"), slug=slug)
    return render(request, "brands/review_detail.html", {"review": review})


class ReviewListView(ListView):
    queryset = Review.objects.select_related("brand").order_by(*NEWEST_FIRST)
    template_name = "brands/review_list.html"
    context_object_name = "reviews"
    paginate_by = 10
