from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver


def profile_photo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    if extension not in {".gif", ".jpg", ".jpeg", ".png", ".webp"}:
        extension = ".jpg"
    return f"profile-pictures/{instance.user_id}/{uuid4().hex}{extension}"


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="skillhub_profile",
    )
    photo = models.FileField(
        upload_to=profile_photo_upload_to,
        blank=True,
    )

    def __str__(self):
        return f"Profile for {self.user}"


@receiver(post_delete, sender=UserProfile)
def delete_profile_photo_file(sender, instance, **kwargs):
    if instance.photo:
        photo = instance.photo
        transaction.on_commit(lambda: photo.delete(save=False))
