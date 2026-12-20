from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone

from .models import Notification


def create_notification(*, recipient, actor, booking, kind, message):
    notification = Notification.objects.create(
        recipient=recipient,
        actor=actor,
        booking=booking,
        kind=kind,
        message=message,
    )
    channel_layer = get_channel_layer()
    if channel_layer is None:
        raise RuntimeError("The notification channel layer is not configured.")

    payload = {
        "id": notification.pk,
        "message": notification.message,
        "url": notification.target_url,
        "created_at": timezone.localtime(notification.created_at).isoformat(),
    }

    def publish_notification():
        async_to_sync(channel_layer.group_send)(
            f"user_notifications_{recipient.pk}",
            {
                "type": "notification.message",
                "notification": payload,
            },
        )

    transaction.on_commit(publish_notification, robust=True)
    return notification


def notification_context(user):
    if not user.is_authenticated:
        return {
            "notification_items": (),
            "unread_notification_count": 0,
        }

    notifications = list(
        Notification.objects.filter(recipient=user)
        .select_related("booking", "booking__service", "actor")[:20]
    )
    return {
        "notification_items": notifications,
        "unread_notification_count": Notification.objects.filter(
            recipient=user,
            is_read=False,
        ).count(),
    }
