from django.urls import path
from . import views

urlpatterns = [
    path("services/<int:service_id>/saved/", views.toggle_saved_service, name="saved_service_toggle"),
    path("settings/", views.settings, name="settings"),
    path("settings/delete/", views.delete_account, name="account_delete"),
    path("", views.client, name="client")
]