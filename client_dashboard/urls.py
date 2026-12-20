from django.urls import path
from . import views

urlpatterns = [
    path("settings/", views.settings, name="settings"),
    path("settings/delete/", views.delete_account, name="account_delete"),
    path("", views.client, name="client")
]