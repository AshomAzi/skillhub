import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Service, ServiceImage


class ServiceCreationTests(TestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.addCleanup(self.media_directory.cleanup)

        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="seller",
            email="seller@example.com",
            password="test-password",
        )
        self.client.force_login(self.user)

    def service_data(self, title, images=None):
        return {
            "title": title,
            "category": Service.Category.TECH,
            "description": "Development and delivery of a web application.",
            "amount": "125.50",
            "billing": Service.Billing.PER_PROJECT,
            "delivery": Service.Delivery.ONE_WEEK,
            "visibility": Service.Visibility.ACTIVE,
            "images": images if images is not None else [self.png_upload("portfolio.png")],
        }

    @staticmethod
    def png_upload(name):
        return SimpleUploadedFile(
            name,
            b"\x89PNG\r\n\x1a\n" + b"\x00" * 8,
            content_type="image/png",
        )

    def test_user_can_create_multiple_services_with_images(self):
        first_response = self.client.post(
            reverse("service_create"),
            self.service_data(
                "API development",
                [self.png_upload("first.png"), self.png_upload("second.png")],
            ),
        )
        second_response = self.client.post(
            reverse("service_create"),
            self.service_data("Database design"),
        )

        self.assertEqual(first_response.status_code, 302)
        self.assertEqual(second_response.status_code, 302)
        self.assertEqual(Service.objects.filter(owner=self.user).count(), 2)
        self.assertEqual(ServiceImage.objects.count(), 3)

        dashboard_response = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard_response, "API development")
        self.assertContains(dashboard_response, "Database design")

    def test_owner_can_edit_service_without_reuploading_images(self):
        self.client.post(
            reverse("service_create"),
            self.service_data("Original service"),
        )
        service = Service.objects.get()
        edit_response = self.client.get(reverse("service_edit", args=[service.pk]))
        data = self.service_data("Updated service", images=[])
        data["description"] = "Updated description."
        data["amount"] = "250"

        self.assertContains(edit_response, reverse("service_edit", args=[service.pk]))
        self.assertContains(edit_response, "Original service")
        response = self.client.post(
            reverse("service_edit", args=[service.pk]),
            data,
        )

        self.assertEqual(response.status_code, 302)
        service.refresh_from_db()
        self.assertEqual(service.title, "Updated service")
        self.assertEqual(service.description, "Updated description.")
        self.assertEqual(service.amount, 250)
        self.assertEqual(service.images.count(), 1)

    def test_owner_replaces_service_images_when_uploading_new_ones(self):
        self.client.post(
            reverse("service_create"),
            self.service_data(
                "Service with old photos",
                [self.png_upload("old-one.png"), self.png_upload("old-two.png")],
            ),
        )
        service = Service.objects.get()
        old_image_names = set(service.images.values_list("image", flat=True))
        replacement_image = self.png_upload("replacement.png")
        data = self.service_data("Service with replacement photos", [replacement_image])

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("service_edit", args=[service.pk]),
                data,
            )

        self.assertEqual(response.status_code, 302)
        new_images = list(service.images.all())
        self.assertEqual(len(new_images), 1)
        self.assertNotIn(new_images[0].image.name, old_image_names)
        for old_image_name in old_image_names:
            self.assertFalse(new_images[0].image.storage.exists(old_image_name))

    def test_other_user_cannot_edit_service(self):
        self.client.post(
            reverse("service_create"),
            self.service_data("Private service"),
        )
        service = Service.objects.get()
        other_user = get_user_model().objects.create_user(
            username="another-seller",
            email="another@example.com",
            password="test-password",
        )
        self.client.force_login(other_user)

        response = self.client.get(reverse("service_edit", args=[service.pk]))

        self.assertEqual(response.status_code, 404)
        service.refresh_from_db()
        self.assertEqual(service.title, "Private service")

    def test_service_is_owned_by_the_authenticated_user(self):
        self.client.post(
            reverse("service_create"),
            self.service_data("Private service"),
        )
        other_user = get_user_model().objects.create_user(
            username="another-seller",
            email="another@example.com",
            password="test-password",
        )
        self.client.force_login(other_user)

        dashboard_response = self.client.get(reverse("dashboard"))

        self.assertNotContains(dashboard_response, "Private service")
        self.assertEqual(Service.objects.get().owner, self.user)

    def test_active_services_are_shown_on_marketplace(self):
        self.client.post(
            reverse("service_create"),
            self.service_data("Marketplace service"),
        )
        Service.objects.create(
            owner=self.user,
            title="Paused service",
            category=Service.Category.TECH,
            description="Not currently available.",
            amount="75",
            billing=Service.Billing.PER_SERVICE,
            delivery=Service.Delivery.ONE_DAY,
            visibility=Service.Visibility.PAUSED,
        )

        response = self.client.get(reverse("home"))

        self.assertContains(response, "Marketplace service")
        self.assertNotContains(response, "Paused service")

    def test_invalid_image_does_not_create_service(self):
        invalid_image = SimpleUploadedFile(
            "not-an-image.png",
            b"<script>alert(1)</script>",
            content_type="image/png",
        )

        response = self.client.post(
            reverse("service_create"),
            self.service_data("Rejected service", [invalid_image]),
        )

        self.assertEqual(response.status_code, 400)
        self.assertContains(
            response,
            "Use a valid PNG, JPEG, GIF, or WebP image.",
            status_code=400,
        )
        self.assertFalse(Service.objects.exists())

    def test_invalid_service_fields_are_shown_without_saving(self):
        data = self.service_data("A valid title")
        data["amount"] = "0"

        response = self.client.post(reverse("service_create"), data)

        self.assertEqual(response.status_code, 400)
        self.assertContains(
            response,
            "Ensure this value is greater than or equal to 1.",
            status_code=400,
        )
        self.assertFalse(Service.objects.exists())

    def test_dashboard_requires_authentication(self):
        self.client.logout()

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 302)
        self.assertIn("/signin/", response["Location"])
