from django.urls import path

from . import api_views

urlpatterns = [
    path("brands/", api_views.BrandListView.as_view(), name="api-brand-list"),
    path("brands/<slug:slug>/", api_views.BrandDetailView.as_view(), name="api-brand-detail"),
    path("industries/", api_views.IndustryListView.as_view(), name="api-industry-list"),
]
