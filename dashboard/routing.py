from django.urls import path

from .consumers import BookingChatConsumer, NotificationConsumer

websocket_urlpatterns = [
    path("ws/notifications/", NotificationConsumer.as_asgi()),
    path("ws/bookings/<int:booking_id>/chat/", BookingChatConsumer.as_asgi()),
]
