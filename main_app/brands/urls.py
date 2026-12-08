from django.urls import path

from . import views

# The /brand/ and /review/ prefixes are WordPress's rewrite slugs, so old links still work.
urlpatterns = [
    path("", views.home, name="home"),
    path("brand/", views.brand_list, name="brand-list"),
    path("brand/<slug:slug>/", views.brand_detail, name="brand-detail"),
    path("review/", views.ReviewListView.as_view(), name="review-list"),
    path("review/page/<int:page>/", views.ReviewListView.as_view(), name="review-list-page"),
    path("review/<slug:slug>/", views.review_detail, name="review-detail"),
]
