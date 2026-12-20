from django import forms
from django.contrib.auth import get_user_model

from dashboard.forms import (
    MAX_SERVICE_IMAGE_SIZE,
    ProviderContactForm,
    supported_image_extension,
)

from .models import UserProfile


class AccountSettingsForm(forms.ModelForm):
    email = forms.EmailField()

    class Meta:
        model = get_user_model()
        fields = ("first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        users_with_email = get_user_model().objects.filter(email__iexact=email)
        if self.instance.pk:
            users_with_email = users_with_email.exclude(pk=self.instance.pk)
        if users_with_email.exists():
            raise forms.ValidationError("An account with that email address already exists.")
        return email


class ProfilePictureForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ("photo",)
        widgets = {
            "photo": forms.FileInput(
                attrs={"accept": "image/png,image/jpeg,image/gif,image/webp"}
            )
        }
        labels = {"photo": "Profile picture"}

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if not self.files.get("photo"):
            return photo
        if photo.size > MAX_SERVICE_IMAGE_SIZE:
            raise forms.ValidationError("The profile picture must be 5 MB or smaller.")

        extension = supported_image_extension(photo)
        if not extension:
            raise forms.ValidationError(
                "Use a valid PNG, JPEG, GIF, or WebP profile picture."
            )
        photo.name = f"profile-picture.{extension}"
        return photo
