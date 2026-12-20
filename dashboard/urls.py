from django.urls import path
from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("orders/<int:booking_id>/chat/", views.booking_chat, name="booking_chat"),
    path("notifications/read/", views.mark_notifications_read, name="notification_mark_read"),
    path("orders/<int:booking_id>/delivery/", views.submit_booking_delivery, name="booking_delivery_submit"),
    path("orders/<int:booking_id>/delivery/download/", views.download_booking_delivery, name="booking_delivery_download"),
    path("orders/<int:booking_id>/review/", views.submit_booking_review, name="booking_review_submit"),
    path("contact/", views.update_provider_contact, name="provider_contact_update"),
    path("orders/<int:booking_id>/status/", views.update_booking_status, name="booking_status_update"),
    path("services/create/", views.create_service, name="service_create"),
    path("services/<int:service_id>/delete/", views.delete_service, name="service_delete"),
    path("services/<int:service_id>/edit/", views.edit_service, name="service_edit"),
]