from urllib.parse import urlsplit

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import (
    Booking,
    ProviderContact,
    Review,
    Service,
    normalize_phone_number,
)


MAX_SERVICE_IMAGE_SIZE = 5 * 1024 * 1024
MAX_DELIVERY_FILE_SIZE = 25 * 1024 * 1024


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


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ("brief", "preferred_date")
        widgets = {
            "brief": forms.Textarea(
                attrs={
                    "rows": 5,
                    "maxlength": 1000,
                    "placeholder": "Describe what you need and any important requirements.",
                }
            ),
            "preferred_date": forms.DateInput(attrs={"type": "date"}),
        }
        labels = {
            "brief": "What do you need?",
            "preferred_date": "Preferred start date (optional)",
        }

    def clean_brief(self):
        brief = self.cleaned_data["brief"].strip()
        if not brief:
            raise forms.ValidationError("Describe what you need before booking.")
        if len(brief) > 1000:
            raise forms.ValidationError("Keep your project brief to 1,000 characters or fewer.")
        return brief

    def clean_preferred_date(self):
        preferred_date = self.cleaned_data.get("preferred_date")
        if preferred_date and preferred_date < timezone.localdate():
            raise forms.ValidationError("Choose today or a future date.")
        return preferred_date


class DeliverySubmissionForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ("delivery_file", "delivery_link", "delivery_note")
        widgets = {
            "delivery_link": forms.URLInput(
                attrs={"placeholder": "https://example.com/project"}
            ),
            "delivery_note": forms.Textarea(
                attrs={
                    "rows": 3,
                    "maxlength": 1000,
                    "placeholder": "Add any handoff notes for your client.",
                }
            ),
        }
        labels = {
            "delivery_file": "Project file (optional)",
            "delivery_link": "Project link (optional)",
            "delivery_note": "Handoff notes (optional)",
        }

    def clean_delivery_file(self):
        delivery_file = self.cleaned_data.get("delivery_file")
        if delivery_file and delivery_file.size > MAX_DELIVERY_FILE_SIZE:
            raise ValidationError("Project files must be 25 MB or smaller.")
        return delivery_file

    def clean_delivery_link(self):
        link = self.cleaned_data.get("delivery_link", "").strip()
        if link:
            parsed_link = urlsplit(link)
            if parsed_link.scheme not in {"http", "https"} or not parsed_link.netloc:
                raise ValidationError("Use a valid http or https project link.")
        return link

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get("delivery_file") and not cleaned_data.get("delivery_link"):
            raise ValidationError("Attach a project file, add a project link, or include both.")
        return cleaned_data


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(
        choices=(("", "Choose a rating"), *Review.RATING_CHOICES),
        coerce=int,
        empty_value=None,
        label="Your rating",
    )

    class Meta:
        model = Review
        fields = ("rating", "comment")
        widgets = {
            "comment": forms.Textarea(
                attrs={
                    "rows": 4,
                    "maxlength": 1000,
                    "placeholder": "What went well? Share useful feedback.",
                }
            ),
        }
        labels = {"comment": "Your review"}

    def clean_comment(self):
        comment = self.cleaned_data["comment"].strip()
        if not comment:
            raise ValidationError("Write a review before submitting.")
        return comment


class ProviderContactForm(forms.ModelForm):
    class Meta:
        model = ProviderContact
        fields = ("phone",)
        labels = {"phone": "Phone number"}

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        normalized_phone = normalize_phone_number(phone)
        if phone and not normalized_phone:
            raise forms.ValidationError("Enter a phone number containing digits.")

        self.instance.phone_normalized = normalized_phone
        existing_contacts = ProviderContact.objects.filter(
            phone_normalized=normalized_phone
        )
        if self.instance.pk:
            existing_contacts = existing_contacts.exclude(pk=self.instance.pk)
        if normalized_phone and existing_contacts.exists():
            raise forms.ValidationError("This phone number is already in use.")
        return phone


def supported_image_extension(image):
    header = image.read(12)
    image.seek(0)
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "webp"
    return None


def validate_service_images(images, required=True):
    if not images:
        return "Select at least one service image." if required else ""

    for image in images:
        if image.size > MAX_SERVICE_IMAGE_SIZE:
            return "Each service image must be 5 MB or smaller."

        extension = supported_image_extension(image)
        if not extension:
            return "Use a valid PNG, JPEG, GIF, or WebP image."

        image.name = f"service-image.{extension}"

    return ""
