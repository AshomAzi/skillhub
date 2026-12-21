from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("providers/<str:username>/", views.provider_profile, name="provider_profile"),
    path("services/<int:service_id>/", views.service_detail, name="service_detail"),
    path("services/<int:service_id>/report/", views.report_service, name="service_report"),
    path("services/<int:service_id>/book/", views.book_service, name="service_book"),
]