from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db import models, transaction
from django.db.models import UniqueConstraint
from django.db.models.signals import post_delete
from django.dispatch import receiver

from skillhub.storage_backends import public_media_storage


def profile_photo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    if extension not in {".gif", ".jpg", ".jpeg", ".png", ".webp"}:
        extension = ".jpg"
    return f"avatars/{instance.user_id}/{uuid4().hex}{extension}"


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="skillhub_profile",
    )
    photo = models.FileField(
        upload_to=profile_photo_upload_to,
        storage=public_media_storage,
        blank=True,
    )

    def __str__(self):
        return f"Profile for {self.user}"


class SavedService(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_services",
    )
    service = models.ForeignKey(
        "dashboard.Service",
        on_delete=models.CASCADE,
        related_name="saved_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        constraints = [
            UniqueConstraint(
                fields=("user", "service"),
                name="unique_saved_service_per_user",
            ),
        ]

    def __str__(self):
        return f"{self.user} saved {self.service}"


@receiver(post_delete, sender=UserProfile)
def delete_profile_photo_file(sender, instance, **kwargs):
    if instance.photo:
        photo = instance.photo
        transaction.on_commit(lambda: photo.delete(save=False))
