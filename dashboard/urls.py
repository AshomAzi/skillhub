from django.urls import path
from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("services/create/", views.create_service, name="service_create"),
    path("services/<int:service_id>/edit/", views.edit_service, name="service_edit"),
]