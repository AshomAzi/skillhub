from decimal import Decimal
import tempfile

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from dashboard.models import Booking, ChatMessage, ProviderContact, Service
from .models import SavedService, UserProfile


class ClientOrdersTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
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
            title="Design service",
            category=Service.Category.CREATIVE_MEDIA,
            description="Design work for a small business.",
            amount="250",
            billing=Service.Billing.PER_PROJECT,
            delivery=Service.Delivery.ONE_WEEK,
        )
        self.client.force_login(self.buyer)

    def create_booking(self, status):
        return Booking.objects.create(
            service=self.service,
            buyer=self.buyer,
            brief="Please prepare the design package.",
            quoted_amount=Decimal("250.00"),
            status=status,
        )

    def test_requester_sees_acceptance_notice_and_provider_contact(self):
        booking = self.create_booking(Booking.Status.IN_PROGRESS)
        ProviderContact.objects.create(user=self.provider, phone="+1 555 0100")
        ChatMessage.objects.create(
            booking=booking,
            sender=self.provider,
            text="I have accepted and can get started soon.",
        )

        response = self.client.get(reverse("client"))

        self.assertContains(response, "Your provider accepted your request.")
        self.assertContains(response, self.provider.email)
        self.assertContains(response, "+1 555 0100")
        self.assertContains(response, "In progress")
        self.assertContains(response, "Reply here in real-time chat")
        self.assertContains(response, "I have accepted and can get started soon.")
        self.assertContains(response, "data-chat-form")

    def test_pending_request_does_not_show_provider_contact(self):
        self.create_booking(Booking.Status.PENDING)
        ProviderContact.objects.create(user=self.provider, phone="+1 555 0100")

        response = self.client.get(reverse("client"))

        self.assertContains(response, "Pending")
        self.assertNotContains(response, self.provider.email)
        self.assertNotContains(response, "+1 555 0100")
        self.assertNotContains(response, "data-chat-form")

    def test_client_dashboard_only_shows_current_users_bookings(self):
        self.create_booking(Booking.Status.IN_PROGRESS)
        other_buyer = get_user_model().objects.create_user(
            username="other",
            email="other@example.com",
            password="test-password",
        )
        Booking.objects.create(
            service=self.service,
            buyer=other_buyer,
            brief="Another person's booking.",
            quoted_amount=Decimal("250.00"),
            status=Booking.Status.IN_PROGRESS,
        )

        response = self.client.get(reverse("client"))

        self.assertContains(response, "Please prepare the design package.")
        self.assertNotContains(response, "Another person's booking.")

    def test_client_dashboard_does_not_show_recently_viewed(self):
        response = self.client.get(reverse("client"))

        self.assertNotContains(response, "Recently viewed")
        self.assertNotContains(response, 'id="recently-viewed-list"')

    def test_client_can_save_and_remove_a_service_from_their_dashboard(self):
        save_response = self.client.post(
            reverse("saved_service_toggle", args=[self.service.pk]),
            {
                "action": "save",
                "next": f"{reverse('client')}#saved",
            },
        )

        self.assertRedirects(save_response, f"{reverse('client')}#saved")
        self.assertTrue(
            SavedService.objects.filter(user=self.buyer, service=self.service).exists()
        )

        dashboard_response = self.client.get(reverse("client"))
        self.assertContains(dashboard_response, self.service.title)
        self.assertContains(dashboard_response, 'id="client-saved-count">1</strong>')
        self.assertContains(dashboard_response, "Remove from saved services")

        remove_response = self.client.post(
            reverse("saved_service_toggle", args=[self.service.pk]),
            {
                "action": "remove",
                "next": f"{reverse('client')}#saved",
            },
        )

        self.assertRedirects(remove_response, f"{reverse('client')}#saved")
        self.assertFalse(
            SavedService.objects.filter(user=self.buyer, service=self.service).exists()
        )

    def test_saved_services_are_private_to_each_client(self):
        SavedService.objects.create(user=self.buyer, service=self.service)
        other_client = get_user_model().objects.create_user(
            username="other-client",
            email="other-client@example.com",
            password="test-password",
        )
        self.client.force_login(other_client)

        response = self.client.get(reverse("client"))

        self.assertContains(response, 'id="client-saved-count">0</strong>')
        self.assertNotContains(response, self.service.title)

    def test_client_dashboard_requires_authentication(self):
        self.client.logout()

        response = self.client.get(reverse("client"))

        self.assertEqual(response.status_code, 302)
        self.assertIn("/signin/", response["Location"])

    def test_client_can_log_out_from_dashboard(self):
        response = self.client.get(reverse("client"))

        self.assertContains(response, reverse("logout"))
        self.assertContains(response, 'name="csrfmiddlewaretoken"')

        logout_response = self.client.post(reverse("logout"))

        self.assertRedirects(logout_response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_account_settings_save_user_details(self):
        response = self.client.get(reverse("settings"))
        self.assertEqual(response.status_code, 200)

        save_response = self.client.post(
            reverse("settings"),
            {
                "action": "save_account",
                "first_name": "Updated",
                "last_name": "Buyer",
                "email": "updated@example.com",
            },
        )

        self.assertRedirects(save_response, reverse("settings"))
        self.buyer.refresh_from_db()
        self.assertEqual(self.buyer.first_name, "Updated")
        self.assertEqual(self.buyer.last_name, "Buyer")
        self.assertEqual(self.buyer.email, "updated@example.com")

    def test_user_can_upload_profile_picture_and_complete_profile(self):
        self.buyer.first_name = "Taylor"
        self.buyer.last_name = "Morgan"
        self.buyer.save(update_fields=("first_name", "last_name"))
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse("settings"),
                    {
                        "action": "save_account",
                        "first_name": self.buyer.first_name,
                        "last_name": self.buyer.last_name,
                        "email": self.buyer.email,
                        "photo": SimpleUploadedFile(
                            "profile.png",
                            b"\x89PNG\r\n\x1a\n" + b"\x00" * 8,
                            content_type="image/png",
                        ),
                    },
                )

                self.assertRedirects(response, reverse("settings"))
                profile = UserProfile.objects.get(user=self.buyer)
                self.assertTrue(profile.photo.name.endswith(".png"))

                dashboard_response = self.client.get(reverse("dashboard"))
                self.assertEqual(
                    dashboard_response.context["profile_completion"],
                    100,
                )
                self.assertContains(dashboard_response, profile.photo.url)
                public_profile_response = self.client.get(
                    reverse("provider_profile", args=[self.buyer.username])
                )
                self.assertContains(public_profile_response, profile.photo.url)

    def test_account_settings_rejects_non_image_profile_picture(self):
        response = self.client.post(
            reverse("settings"),
            {
                "action": "save_account",
                "first_name": self.buyer.first_name,
                "last_name": self.buyer.last_name,
                "email": self.buyer.email,
                "photo": SimpleUploadedFile(
                    "profile.txt",
                    b"not an image",
                    content_type="text/plain",
                ),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Use a valid PNG, JPEG, GIF, or WebP profile picture.")
        self.assertFalse(UserProfile.objects.filter(user=self.buyer).exists())

    def test_account_settings_save_provider_phone(self):
        response = self.client.post(
            reverse("settings"),
            {
                "action": "save_contact",
                "phone": "+1 555 0199",
            },
        )

        self.assertRedirects(response, reverse("settings"))
        self.assertEqual(
            ProviderContact.objects.get(user=self.buyer).phone,
            "+1 555 0199",
        )

    def test_account_settings_rejects_a_phone_number_already_in_use(self):
        ProviderContact.objects.create(
            user=self.provider,
            phone="+1 (555) 0199",
        )

        response = self.client.post(
            reverse("settings"),
            {
                "action": "save_contact",
                "phone": "+1-555-0199",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This phone number is already in use.")
        self.assertFalse(ProviderContact.objects.filter(user=self.buyer).exists())

    def test_account_settings_allows_user_to_keep_their_own_phone(self):
        ProviderContact.objects.create(
            user=self.buyer,
            phone="+1 (555) 0199",
        )

        response = self.client.post(
            reverse("settings"),
            {
                "action": "save_contact",
                "phone": "+1-555-0199",
            },
        )

        self.assertRedirects(response, reverse("settings"))
        self.assertEqual(
            ProviderContact.objects.get(user=self.buyer).phone,
            "+1-555-0199",
        )

    def test_database_rejects_duplicate_phone_numbers_with_different_formatting(self):
        ProviderContact.objects.create(
            user=self.provider,
            phone="+1 (555) 0199",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProviderContact.objects.create(
                    user=self.buyer,
                    phone="+1-555-0199",
                )

    def test_account_settings_requires_authentication(self):
        self.client.logout()

        response = self.client.get(reverse("settings"))

        self.assertEqual(response.status_code, 302)
        self.assertIn("/signin/", response["Location"])

    def test_account_settings_can_change_password_without_logout(self):
        response = self.client.post(
            reverse("settings"),
            {
                "action": "change_password",
                "old_password": "test-password",
                "new_password1": "a-new-test-password",
                "new_password2": "a-new-test-password",
            },
        )

        self.assertRedirects(response, reverse("settings"))
        self.buyer.refresh_from_db()
        self.assertTrue(self.buyer.check_password("a-new-test-password"))
        self.assertEqual(response.wsgi_request.user, self.buyer)

    def test_account_deletion_requires_an_explicit_confirmation(self):
        confirmation_page = self.client.get(reverse("account_delete"))

        self.assertContains(confirmation_page, "Delete your account?")
        self.assertContains(confirmation_page, "name=\"confirm_delete\"")
        self.assertContains(confirmation_page, "csrfmiddlewaretoken")

        response = self.client.post(reverse("account_delete"), {})

        self.assertEqual(response.status_code, 400)
        self.assertTrue(get_user_model().objects.filter(pk=self.buyer.pk).exists())

    def test_confirmed_account_deletion_removes_owned_data_and_logs_user_out(self):
        owned_service = Service.objects.create(
            owner=self.buyer,
            title="Service owned by account being deleted",
            category=Service.Category.TECH,
            description="This listing should be removed with the account.",
            amount="100",
            billing=Service.Billing.PER_PROJECT,
            delivery=Service.Delivery.ONE_WEEK,
        )
        owned_booking = Booking.objects.create(
            service=owned_service,
            buyer=self.provider,
            brief="A booking linked to the account owner's listing.",
            quoted_amount="100",
            status=Booking.Status.IN_PROGRESS,
        )
        ChatMessage.objects.create(
            booking=owned_booking,
            sender=self.buyer,
            text="This history should be removed with the account.",
        )
        ProviderContact.objects.create(user=self.buyer, phone="+1 555 0133")

        response = self.client.post(
            reverse("account_delete"),
            {"confirm_delete": "yes"},
        )

        self.assertRedirects(response, reverse("home"))
        self.assertFalse(get_user_model().objects.filter(pk=self.buyer.pk).exists())
        self.assertFalse(Service.objects.filter(pk=owned_service.pk).exists())
        self.assertFalse(Booking.objects.filter(pk=owned_booking.pk).exists())
        self.assertFalse(ChatMessage.objects.filter(booking=owned_booking).exists())
        self.assertFalse(ProviderContact.objects.filter(user_id=self.buyer.pk).exists())
        self.assertNotIn("_auth_user_id", self.client.session)
