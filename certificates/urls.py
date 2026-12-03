"""Certificates URL routing."""

from django.urls import path

from . import views

app_name = "certificates"

urlpatterns = [
    path("", views.certificate_list, name="certificate_list"),
    path("issue/", views.issue_create, name="issue_create"),
    path("<int:cert_id>/", views.certificate_detail, name="certificate_detail"),
    path("<int:cert_id>/revoke/", views.revoke_certificate_view, name="revoke_certificate"),
]
