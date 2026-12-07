from django.urls import path

from . import api_views

urlpatterns = [
    path("brands/", api_views.BrandListView.as_view(), name="api-brand-list"),
    path("industries/", api_views.IndustryListView.as_view(), name="api-industry-list"),
]
