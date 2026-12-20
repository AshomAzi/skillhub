from channels.generic.websocket import JsonWebsocketConsumer
from asgiref.sync import async_to_sync
from django.utils import timezone

from .models import Booking, ChatMessage, Notification
from .notifications import create_notification


class BookingChatConsumer(JsonWebsocketConsumer):
    def connect(self):
        self.booking_id = self.scope["url_route"]["kwargs"]["booking_id"]
        self.booking = self._get_accessible_booking()
        if self.booking is None:
            self.close(code=4403)
            return

        self.group_name = f"booking_chat_{self.booking_id}"
        async_to_sync(self.channel_layer.group_add)(self.group_name, self.channel_name)
        self.accept()

        messages = (
            ChatMessage.objects.filter(booking=self.booking)
            .select_related("sender")
            .order_by("-created_at", "-pk")[:100]
        )
        for message in reversed(list(messages)):
            self.send_json(self._serialize_message(message))

    def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            async_to_sync(self.channel_layer.group_discard)(
                self.group_name,
                self.channel_name,
            )

    def receive_json(self, content, **kwargs):
        if not isinstance(content, dict):
            self.send_json({"type": "error", "message": "Send a message as JSON."})
            return

        text = content.get("text")
        if not isinstance(text, str) or not text.strip():
            self.send_json({"type": "error", "message": "Enter a message first."})
            return
        text = text.strip()
        if len(text) > 2000:
            self.send_json(
                {"type": "error", "message": "Messages must be 2,000 characters or fewer."}
            )
            return

        self.booking = self._get_accessible_booking()
        if self.booking is None:
            self.send_json(
                {"type": "error", "message": "Chat is no longer available for this booking."}
            )
            self.close(code=4403)
            return

        message = ChatMessage.objects.create(
            booking=self.booking,
            sender=self.scope["user"],
            text=text,
        )
        recipient = (
            self.booking.service.owner
            if message.sender_id == self.booking.buyer_id
            else self.booking.buyer
        )
        sender_name = message.sender.get_full_name() or message.sender.username
        create_notification(
            recipient=recipient,
            actor=message.sender,
            booking=self.booking,
            kind=Notification.Kind.CHAT_MESSAGE,
            message=f'New message from {sender_name} about "{self.booking.service.title}".',
        )
        async_to_sync(self.channel_layer.group_send)(
            self.group_name,
            {
                "type": "chat.message",
                "message": self._serialize_message(message),
            },
        )

    def chat_message(self, event):
        self.send_json({"type": "message", **event["message"]})

    def _get_accessible_booking(self):
        user = self.scope["user"]
        if not user.is_authenticated:
            return None

        try:
            booking = Booking.objects.select_related("service", "buyer").get(
                pk=self.booking_id,
                status__in=Booking.ACCEPTED_STATUSES,
            )
        except Booking.DoesNotExist:
            return None

        if user.pk not in (booking.buyer_id, booking.service.owner_id):
            return None
        return booking

    @staticmethod
    def _serialize_message(message):
        sender = message.sender
        return {
            "id": message.pk,
            "sender_id": sender.pk,
            "sender": sender.get_full_name() or sender.username,
            "text": message.text,
            "created_at": timezone.localtime(message.created_at).isoformat(),
        }


class NotificationConsumer(JsonWebsocketConsumer):
    def connect(self):
        user = self.scope["user"]
        if not user.is_authenticated:
            self.close(code=4401)
            return

        self.group_name = f"user_notifications_{user.pk}"
        async_to_sync(self.channel_layer.group_add)(self.group_name, self.channel_name)
        self.accept()

    def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            async_to_sync(self.channel_layer.group_discard)(
                self.group_name,
                self.channel_name,
            )

    def notification_message(self, event):
        self.send_json({"type": "notification", **event["notification"]})
