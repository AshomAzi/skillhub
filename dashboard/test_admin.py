import tempfile

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from .models import (
    Booking,
    ChatMessage,
    Notification,
    ProviderContact,
    Review,
    Service,
    ServiceImage,
    ServiceReport,
)


class ModerationAdminTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin_user = user_model.objects.create_superuser(
            username="moderator",
            email="moderator@example.com",
            password="test-password",
        )
        self.provider = user_model.objects.create_user(
            username="provider",
            email="provider@example.com",
            password="test-password",
        )
        self.buyer = user_model.objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="test-password",
        )
        self.service = Service.objects.create(
            owner=self.provider,
            title="Web design",
            category=Service.Category.TECH,
            description="Website design and implementation.",
            amount="250",
            billing=Service.Billing.PER_PROJECT,
            delivery=Service.Delivery.ONE_WEEK,
        )
        self.booking = Booking.objects.create(
            service=self.service,
            buyer=self.buyer,
            brief="Create a small website.",
            quoted_amount="250.00",
        )
        self.client.force_login(self.admin_user)

    def test_moderation_models_are_available_in_admin(self):
        models = (
            Booking,
            ChatMessage,
            Notification,
            ProviderContact,
            Review,
            Service,
            ServiceImage,
            ServiceReport,
            get_user_model(),
        )

        for model in models:
            with self.subTest(model=model.__name__):
                self.assertTrue(admin.site.is_registered(model))

    def test_booking_admin_keeps_original_quote_read_only(self):
        change_url = reverse("admin:dashboard_booking_change", args=[self.booking.pk])

        response = self.client.post(
            change_url,
            {
                "status": Booking.Status.COMPLETED,
                "quoted_amount": "1.00",
                "_save": "Save",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.booking.refresh_from_db()
        self.assertEqual(str(self.booking.quoted_amount), "250.00")
        self.assertEqual(self.booking.status, Booking.Status.COMPLETED)
        self.assertNotContains(
            self.client.get(change_url),
            'name="quoted_amount"',
        )

    def test_report_action_pauses_service_and_records_moderation(self):
        report = ServiceReport.objects.create(
            service=self.service,
            service_title=self.service.title,
            reporter=self.buyer,
            reason=ServiceReport.Reason.SUSPECTED_FRAUD,
            details="Please review this listing.",
        )

        response = self.client.post(
            reverse("admin:dashboard_servicereport_changelist"),
            {
                "action": "pause_reported_services",
                "_selected_action": [str(report.pk)],
                "index": "0",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.service.refresh_from_db()
        report.refresh_from_db()
        self.assertEqual(self.service.visibility, Service.Visibility.PAUSED)
        self.assertEqual(report.status, ServiceReport.Status.ACTION_TAKEN)
        self.assertEqual(report.reviewed_by, self.admin_user)
        self.assertIsNotNone(report.reviewed_at)

    def test_service_with_booking_history_cannot_be_deleted(self):
        factory = RequestFactory()
        request = factory.get("/")
        request.user = self.admin_user
        service_admin = admin.site._registry[Service]
        unbooked_service = Service.objects.create(
            owner=self.provider,
            title="Unbooked service",
            category=Service.Category.TECH,
            description="A service without bookings.",
            amount="100",
            billing=Service.Billing.PER_SERVICE,
            delivery=Service.Delivery.ONE_DAY,
        )

        self.assertFalse(service_admin.has_delete_permission(request, self.service))
        self.assertTrue(service_admin.has_delete_permission(request, unbooked_service))

    def test_user_admin_disables_deletion_to_preserve_account_history(self):
        request = RequestFactory().get("/")
        request.user = self.admin_user

        self.assertFalse(admin.site._registry[get_user_model()].has_delete_permission(request))


class ServiceImageStorageTests(TestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.addCleanup(self.media_directory.cleanup)
        self.provider = get_user_model().objects.create_user(
            username="image-provider",
            email="image-provider@example.com",
            password="test-password",
        )
        self.service = Service.objects.create(
            owner=self.provider,
            title="Service with portfolio",
            category=Service.Category.TECH,
            description="A service with a portfolio image.",
            amount="100",
            billing=Service.Billing.PER_SERVICE,
            delivery=Service.Delivery.ONE_DAY,
        )

    def test_deleting_service_image_removes_its_file(self):
        image = ServiceImage.objects.create(
            service=self.service,
            image=SimpleUploadedFile("portfolio.png", b"test-image"),
        )
        image_name = image.image.name

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            image.delete()
            self.assertTrue(
                image.image.storage.exists(image_name)
            )

        self.assertEqual(len(callbacks), 1)
        self.assertFalse(image.image.storage.exists(image_name))
