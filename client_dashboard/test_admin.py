import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import UserProfile


class UserProfileAdminTests(TestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.addCleanup(self.media_directory.cleanup)
        user_model = get_user_model()
        self.admin_user = user_model.objects.create_superuser(
            username="profile-moderator",
            email="profile-moderator@example.com",
            password="test-password",
        )
        self.user = user_model.objects.create_user(
            username="profile-owner",
            email="profile-owner@example.com",
            password="test-password",
        )
        self.profile = UserProfile.objects.create(
            user=self.user,
            photo=SimpleUploadedFile("profile.png", b"profile-image"),
        )
        self.photo_name = self.profile.photo.name
        self.client.force_login(self.admin_user)

    def test_admin_action_removes_profile_photo_file_and_clears_field(self):
        response = self.client.post(
            reverse("admin:client_dashboard_userprofile_changelist"),
            {
                "action": "clear_profile_photos",
                "_selected_action": [str(self.profile.pk)],
                "index": "0",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.profile.refresh_from_db()
        self.assertFalse(self.profile.photo)
        self.assertFalse(
            UserProfile._meta.get_field("photo").storage.exists(self.photo_name)
        )
