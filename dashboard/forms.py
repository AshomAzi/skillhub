from django import forms

from .models import Service


MAX_SERVICE_IMAGE_SIZE = 5 * 1024 * 1024


class ServiceForm(forms.ModelForm):
    class Meta:
        model = Service
        fields = (
            "title",
            "category",
            "description",
            "amount",
            "billing",
            "delivery",
            "visibility",
        )


def validate_service_images(images, required=True):
    if not images:
        return "Select at least one service image." if required else ""

    for image in images:
        if image.size > MAX_SERVICE_IMAGE_SIZE:
            return "Each service image must be 5 MB or smaller."

        header = image.read(12)
        image.seek(0)
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            extension = "png"
        elif header.startswith(b"\xff\xd8\xff"):
            extension = "jpg"
        elif header.startswith((b"GIF87a", b"GIF89a")):
            extension = "gif"
        elif header[:4] == b"RIFF" and header[8:12] == b"WEBP":
            extension = "webp"
        else:
            return "Use a valid PNG, JPEG, GIF, or WebP image."

        image.name = f"service-image.{extension}"

    return ""
