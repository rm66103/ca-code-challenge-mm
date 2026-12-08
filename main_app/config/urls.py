from django.urls import include, path
from django.views.generic import TemplateView

from brands.api_views import BrandDetailView, BrandListView

urlpatterns = [
    path("", include("brands.urls")),
    path("about/", TemplateView.as_view(template_name="pages/about.html"), name="about"),
    path("contact/", TemplateView.as_view(template_name="pages/contact.html"), name="contact"),
    path("api/v1/", include("brands.api_urls")),
    # The spec's unversioned URLs serve the same views as /api/v1/brands/ (4i).
    path("api/brands/", BrandListView.as_view(), name="api-brand-list-unversioned"),
    path("api/brands/<slug:slug>/", BrandDetailView.as_view(), name="api-brand-detail-unversioned"),
]
