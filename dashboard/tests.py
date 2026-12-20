from datetime import timedelta
from decimal import Decimal
import tempfile

from django.contrib.auth import get_user_model
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from django.urls import reverse

from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from channels.db import database_sync_to_async

from skillhub.asgi import application as asgi_application

from .models import (
    Booking,
    ChatMessage,
    Notification,
    ProviderContact,
    Review,
    Service,
    ServiceImage,
)
from .routing import websocket_urlpatterns


class ServiceCreationTestMixin:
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

    def test_only_service_owner_can_delete_and_owner_removes_service_bookings_and_images(self):
        self.client.post(
            reverse("service_create"),
            self.service_data("Service to delete"),
        )
        service = Service.objects.get()
        booking = Booking.objects.create(
            service=service,
            buyer=get_user_model().objects.create_user(
                username="service-buyer",
                email="service-buyer@example.com",
                password="test-password",
            ),
            brief="Please complete this service.",
            quoted_amount=service.amount,
        )
        image_names = list(service.images.values_list("image", flat=True))
        delete_url = reverse("service_delete", args=[service.pk])
        another_owner = get_user_model().objects.create_user(
            username="another-service-owner",
            email="another-service-owner@example.com",
            password="test-password",
        )
        self.client.force_login(another_owner)

        forbidden_response = self.client.post(delete_url)
        self.assertEqual(forbidden_response.status_code, 404)
        self.assertTrue(Service.objects.filter(pk=service.pk).exists())

        self.client.force_login(self.user)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(delete_url)

        self.assertRedirects(response, f"{reverse('dashboard')}#services")
        self.assertFalse(Service.objects.filter(pk=service.pk).exists())
        self.assertFalse(Booking.objects.filter(pk=booking.pk).exists())
        for image_name in image_names:
            self.assertFalse(
                ServiceImage._meta.get_field("image").storage.exists(image_name)
            )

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
        self.assertContains(
            response,
            reverse("service_detail", args=[Service.objects.get(title="Marketplace service").pk]),
        )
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

    def create_service(self, visibility=Service.Visibility.ACTIVE):
        return Service.objects.create(
            owner=self.user,
            title="Bookable service",
            category=Service.Category.TECH,
            description="A service with enough detail to understand the offer.",
            amount="125.50",
            billing=Service.Billing.PER_PROJECT,
            delivery=Service.Delivery.ONE_WEEK,
            visibility=visibility,
        )

    def test_active_service_has_a_public_detail_page(self):
        service = self.create_service()
        buyer = get_user_model().objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="test-password",
        )
        self.client.force_login(buyer)

        response = self.client.get(reverse("service_detail", args=[service.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, service.title)
        self.assertContains(response, "Send booking request")

    def test_paused_service_is_not_publicly_viewable_or_bookable(self):
        service = self.create_service(visibility=Service.Visibility.PAUSED)

        detail_response = self.client.get(reverse("service_detail", args=[service.pk]))
        booking_response = self.client.post(
            reverse("service_book", args=[service.pk]),
            {"brief": "I need this service completed for my project."},
        )

        self.assertEqual(detail_response.status_code, 404)
        self.assertEqual(booking_response.status_code, 404)
        self.assertFalse(Booking.objects.exists())

    def test_authenticated_user_can_book_service_at_current_price(self):
        service = self.create_service()
        buyer = get_user_model().objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="test-password",
        )
        self.client.force_login(buyer)

        response = self.client.post(
            reverse("service_book", args=[service.pk]),
            {
                "brief": "I need a responsive website built for my business.",
                "preferred_date": "",
            },
        )

        booking = Booking.objects.get()
        self.assertRedirects(response, reverse("service_detail", args=[service.pk]))
        self.assertEqual(booking.buyer, buyer)
        self.assertEqual(booking.service, service)
        self.assertEqual(booking.quoted_amount, Decimal("125.50"))
        self.assertEqual(booking.status, Booking.Status.PENDING)


class BookingChatAccessTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.provider = user_model.objects.create_user(
            username="chat-provider",
            email="chat-provider@example.com",
            password="test-password",
        )
        self.buyer = user_model.objects.create_user(
            username="chat-buyer",
            email="chat-buyer@example.com",
            password="test-password",
        )
        self.service = Service.objects.create(
            owner=self.provider,
            title="Chat-enabled service",
            category=Service.Category.TECH,
            description="A service for testing booking chat access.",
            amount="100",
            billing=Service.Billing.PER_PROJECT,
            delivery=Service.Delivery.ONE_WEEK,
        )
        self.booking = Booking.objects.create(
            service=self.service,
            buyer=self.buyer,
            brief="Please help with my project.",
            quoted_amount="100",
            status=Booking.Status.IN_PROGRESS,
        )

    def test_buyer_and_provider_can_open_chat_and_read_history(self):
        ChatMessage.objects.create(
            booking=self.booking,
            sender=self.buyer,
            text="Hello from the buyer.",
        )
        chat_url = reverse("booking_chat", args=[self.booking.pk])

        self.client.force_login(self.buyer)
        buyer_response = self.client.get(chat_url)
        self.assertContains(buyer_response, "Hello from the buyer.")
        self.assertContains(buyer_response, "Chatting with chat-provider")

        self.client.force_login(self.provider)
        provider_response = self.client.get(chat_url)
        self.assertContains(provider_response, "Hello from the buyer.")
        self.assertContains(provider_response, "Chatting with chat-buyer")

    def test_pending_booking_or_nonparticipant_cannot_open_chat(self):
        chat_url = reverse("booking_chat", args=[self.booking.pk])
        self.booking.status = Booking.Status.PENDING
        self.booking.save(update_fields=("status",))
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(chat_url).status_code, 404)

        self.booking.status = Booking.Status.IN_PROGRESS
        self.booking.save(update_fields=("status",))
        other_user = get_user_model().objects.create_user(
            username="not-in-chat",
            email="not-in-chat@example.com",
            password="test-password",
        )
        self.client.force_login(other_user)
        self.assertEqual(self.client.get(chat_url).status_code, 404)

    def test_accepted_booking_dashboards_link_to_chat(self):
        self.client.force_login(self.buyer)
        buyer_orders = self.client.get(reverse("client"))
        self.assertContains(buyer_orders, reverse("booking_chat", args=[self.booking.pk]))

        self.client.force_login(self.provider)
        provider_orders = self.client.get(reverse("dashboard"))
        self.assertContains(provider_orders, reverse("booking_chat", args=[self.booking.pk]))


@override_settings(
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
    ALLOWED_HOSTS=["testserver"],
)
class BookingChatWebsocketTests(TransactionTestCase):
    def setUp(self):
        user_model = get_user_model()
        self.provider = user_model.objects.create_user(
            username="ws-provider",
            email="ws-provider@example.com",
            password="test-password",
        )
        self.buyer = user_model.objects.create_user(
            username="ws-buyer",
            email="ws-buyer@example.com",
            password="test-password",
        )
        self.outsider = user_model.objects.create_user(
            username="ws-outsider",
            email="ws-outsider@example.com",
            password="test-password",
        )
        service = Service.objects.create(
            owner=self.provider,
            title="Websocket chat service",
            category=Service.Category.TECH,
            description="A service for testing realtime messaging.",
            amount="100",
            billing=Service.Billing.PER_PROJECT,
            delivery=Service.Delivery.ONE_WEEK,
        )
        self.booking = Booking.objects.create(
            service=service,
            buyer=self.buyer,
            brief="Please help with my project.",
            quoted_amount="100",
            status=Booking.Status.IN_PROGRESS,
        )

    @staticmethod
    def authenticated_application(user):
        router = URLRouter(websocket_urlpatterns)

        async def application(scope, receive, send):
            scope["user"] = user
            await router(scope, receive, send)

        return application

    async def test_booking_participants_exchange_persisted_messages(self):
        path = f"/ws/bookings/{self.booking.pk}/chat/"
        buyer = WebsocketCommunicator(
            self.authenticated_application(self.buyer),
            path,
        )
        provider = WebsocketCommunicator(
            self.authenticated_application(self.provider),
            path,
        )
        buyer_connected, _ = await buyer.connect()
        provider_connected, _ = await provider.connect()
        self.assertTrue(buyer_connected)
        self.assertTrue(provider_connected)

        await buyer.send_json_to({"text": "Can you start tomorrow?"})
        buyer_message = await buyer.receive_json_from()
        provider_message = await provider.receive_json_from()

        self.assertEqual(buyer_message["type"], "message")
        self.assertEqual(provider_message["text"], "Can you start tomorrow?")
        self.assertEqual(provider_message["sender"], self.buyer.username)
        stored_message = await database_sync_to_async(ChatMessage.objects.get)(
            booking=self.booking,
        )
        self.assertEqual(stored_message.sender_id, self.buyer.pk)
        self.assertEqual(stored_message.text, "Can you start tomorrow?")
        await buyer.disconnect()
        await provider.disconnect()

    async def test_chat_messages_notify_the_other_participant_in_realtime(self):
        buyer_chat = WebsocketCommunicator(
            self.authenticated_application(self.buyer),
            f"/ws/bookings/{self.booking.pk}/chat/",
        )
        buyer_notifications = WebsocketCommunicator(
            self.authenticated_application(self.buyer),
            "/ws/notifications/",
        )
        provider_notifications = WebsocketCommunicator(
            self.authenticated_application(self.provider),
            "/ws/notifications/",
        )
        self.assertTrue((await buyer_chat.connect())[0])
        self.assertTrue((await buyer_notifications.connect())[0])
        self.assertTrue((await provider_notifications.connect())[0])

        await buyer_chat.send_json_to({"text": "Can you share an update?"})
        await buyer_chat.receive_json_from()
        provider_notice = await provider_notifications.receive_json_from()

        self.assertEqual(provider_notice["type"], "notification")
        self.assertIn(self.booking.service.title, provider_notice["message"])
        self.assertEqual(
            await database_sync_to_async(
                Notification.objects.filter(
                    recipient=self.provider,
                    kind=Notification.Kind.CHAT_MESSAGE,
                ).count
            )(),
            1,
        )

        provider_chat = WebsocketCommunicator(
            self.authenticated_application(self.provider),
            f"/ws/bookings/{self.booking.pk}/chat/",
        )
        self.assertTrue((await provider_chat.connect())[0])
        await provider_chat.receive_json_from()
        await provider_chat.send_json_to({"text": "I will send details shortly."})
        await provider_chat.receive_json_from()
        buyer_notice = await buyer_notifications.receive_json_from()
        self.assertEqual(buyer_notice["type"], "notification")
        self.assertIn("New message from", buyer_notice["message"])

        await buyer_chat.disconnect()
        await provider_chat.disconnect()
        await buyer_notifications.disconnect()
        await provider_notifications.disconnect()

    async def test_authenticated_session_connects_through_project_asgi_application(self):
        await database_sync_to_async(self.client.force_login)(self.buyer)
        session_cookie = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        communicator = WebsocketCommunicator(
            asgi_application,
            f"/ws/bookings/{self.booking.pk}/chat/",
            headers=[
                (b"host", b"testserver"),
                (b"origin", b"http://testserver"),
                (
                    b"cookie",
                    f"{settings.SESSION_COOKIE_NAME}={session_cookie}".encode(),
                ),
            ],
        )

        connected, _ = await communicator.connect()

        self.assertTrue(connected)
        await communicator.disconnect()

    async def test_outsider_and_pending_booking_are_rejected(self):
        path = f"/ws/bookings/{self.booking.pk}/chat/"
        outsider = WebsocketCommunicator(
            self.authenticated_application(self.outsider),
            path,
        )
        outsider_connected, _ = await outsider.connect()
        self.assertFalse(outsider_connected)

        await database_sync_to_async(
            Booking.objects.filter(pk=self.booking.pk).update
        )(status=Booking.Status.PENDING)
        buyer = WebsocketCommunicator(
            self.authenticated_application(self.buyer),
            path,
        )
        buyer_connected, _ = await buyer.connect()
        self.assertFalse(buyer_connected)


class ServiceCreationTests(ServiceCreationTestMixin, TestCase):
    def test_getting_service_create_link_opens_creation_dialog(self):
        response = self.client.get(reverse("service_create"))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["open_service_dialog"])
        self.assertContains(response, '<dialog class="dashboard-dialog" id="service-dialog" open>')
        self.assertContains(response, reverse("service_create"))

    def test_provider_dashboard_shows_incoming_booking(self):
        service = self.create_service()
        buyer = get_user_model().objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="test-password",
        )
        self.client.force_login(buyer)
        self.client.post(
            reverse("service_book", args=[service.pk]),
            {"brief": "Please build a small website for my business."},
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse("dashboard"))

        self.assertContains(response, service.title)
        self.assertContains(response, "Please build a small website for my business.")
        self.assertContains(response, "buyer")
        self.assertContains(response, '<strong id="pending-order-count">1</strong>', html=True)
        self.assertEqual(response.context["pending_order_count"], 1)
        notification = Notification.objects.get(recipient=self.user)
        self.assertEqual(notification.kind, Notification.Kind.BOOKING_REQUEST)
        self.assertContains(response, notification.message)
        self.assertContains(response, "data-notifications-trigger")
        self.assertContains(response, "<svg viewBox=\"0 0 24 24\"", html=False)

    def test_user_can_mark_notifications_as_read(self):
        service = self.create_service()
        buyer = get_user_model().objects.create_user(
            username="notification-buyer",
            email="notification-buyer@example.com",
            password="test-password",
        )
        booking = Booking.objects.create(
            service=service,
            buyer=buyer,
            brief="Please help with a notification test.",
            quoted_amount=service.amount,
        )
        notification = Notification.objects.create(
            recipient=self.user,
            actor=buyer,
            booking=booking,
            kind=Notification.Kind.BOOKING_REQUEST,
            message="A test booking notification.",
        )

        response = self.client.post(
            reverse("notification_mark_read"),
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"success": True, "unread_count": 0})
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_buyer_cannot_create_a_second_active_booking_for_service(self):
        service = self.create_service()
        buyer = get_user_model().objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="test-password",
        )
        self.client.force_login(buyer)
        request_data = {"brief": "I need a responsive website built for my business."}

        first_response = self.client.post(
            reverse("service_book", args=[service.pk]),
            request_data,
        )
        second_response = self.client.post(
            reverse("service_book", args=[service.pk]),
            request_data,
        )

        self.assertEqual(first_response.status_code, 302)
        self.assertEqual(second_response.status_code, 302)
        self.assertEqual(Booking.objects.count(), 1)

    def test_service_owner_cannot_book_own_service(self):
        service = self.create_service()

        response = self.client.post(
            reverse("service_book", args=[service.pk]),
            {"brief": "I want to book my own service."},
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Booking.objects.exists())

    def test_provider_can_accept_booking_and_share_contact_details(self):
        service = self.create_service()
        buyer = get_user_model().objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="test-password",
        )
        self.client.force_login(buyer)
        self.client.post(
            reverse("service_book", args=[service.pk]),
            {"brief": "I need this service for my project."},
        )
        detail_url = reverse("service_detail", args=[service.pk])
        before_acceptance = self.client.get(detail_url)
        self.assertNotContains(before_acceptance, self.user.email)

        self.client.force_login(self.user)
        contact_response = self.client.post(
            reverse("provider_contact_update"),
            {"phone": "+1 555 0100"},
        )
        booking = Booking.objects.get()
        accept_response = self.client.post(
            reverse("booking_status_update", args=[booking.pk]),
            {"action": "accept"},
        )
        booking.refresh_from_db()

        self.assertRedirects(contact_response, f"{reverse('dashboard')}#profile")
        self.assertEqual(ProviderContact.objects.get(user=self.user).phone, "+1 555 0100")
        self.assertRedirects(accept_response, f"{reverse('dashboard')}#orders")
        self.assertEqual(booking.status, Booking.Status.IN_PROGRESS)

        self.client.force_login(buyer)
        after_acceptance = self.client.get(detail_url)

        self.assertContains(after_acceptance, self.user.email)
        self.assertContains(after_acceptance, "+1 555 0100")
        self.client.logout()
        public_detail = self.client.get(detail_url)
        self.assertNotContains(public_detail, self.user.email)
        self.assertNotContains(public_detail, "+1 555 0100")

    def test_provider_can_reject_booking_without_sharing_contact(self):
        service = self.create_service()
        buyer = get_user_model().objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="test-password",
        )
        booking = Booking.objects.create(
            service=service,
            buyer=buyer,
            brief="Please complete this work.",
            quoted_amount=Decimal("125.50"),
        )
        ProviderContact.objects.create(user=self.user, phone="+1 555 0100")

        response = self.client.post(
            reverse("booking_status_update", args=[booking.pk]),
            {"action": "reject"},
        )

        self.assertRedirects(response, f"{reverse('dashboard')}#orders")
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.DECLINED)

        self.client.force_login(buyer)
        detail_response = self.client.get(reverse("service_detail", args=[service.pk]))
        self.assertNotContains(detail_response, self.user.email)
        self.assertNotContains(detail_response, "+1 555 0100")

    def test_only_service_provider_can_change_booking_status(self):
        service = self.create_service()
        buyer = get_user_model().objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="test-password",
        )
        booking = Booking.objects.create(
            service=service,
            buyer=buyer,
            brief="Please complete this work.",
            quoted_amount=Decimal("125.50"),
        )
        self.client.force_login(buyer)

        response = self.client.post(
            reverse("booking_status_update", args=[booking.pk]),
            {"action": "accept"},
        )

        self.assertEqual(response.status_code, 404)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_booking_rejects_a_past_preferred_date(self):
        service = self.create_service()
        buyer = get_user_model().objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="test-password",
        )
        self.client.force_login(buyer)

        response = self.client.post(
            reverse("service_book", args=[service.pk]),
            {
                "brief": "I need a responsive website built for my business.",
                "preferred_date": (timezone.localdate() - timedelta(days=1)).isoformat(),
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "Choose today or a future date.", status_code=400)
        self.assertFalse(Booking.objects.exists())

    def test_login_returns_user_to_service_after_authentication(self):
        service = self.create_service()
        self.client.logout()

        response = self.client.post(
            reverse("login"),
            {
                "email": self.user.email,
                "password": "test-password",
                "next": reverse("service_detail", args=[service.pk]),
            },
        )

        self.assertRedirects(response, reverse("service_detail", args=[service.pk]))

    def test_login_does_not_redirect_to_an_external_next_url(self):
        self.client.logout()

        response = self.client.post(
            reverse("login"),
            {
                "email": self.user.email,
                "password": "test-password",
                "next": "https://example.invalid/",
            },
        )

        self.assertRedirects(response, reverse("home"))


class ProjectDeliveryAndReviewTests(TestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.addCleanup(self.media_directory.cleanup)

        user_model = get_user_model()
        self.provider = user_model.objects.create_user(
            username="delivery-provider",
            first_name="Dana",
            last_name="Provider",
            email="delivery-provider@example.com",
            password="test-password",
        )
        self.buyer = user_model.objects.create_user(
            username="delivery-buyer",
            email="delivery-buyer@example.com",
            password="test-password",
        )
        self.service = Service.objects.create(
            owner=self.provider,
            title="Completed design package",
            category=Service.Category.CREATIVE_MEDIA,
            description="A complete design deliverable.",
            amount="250",
            billing=Service.Billing.PER_PROJECT,
            delivery=Service.Delivery.ONE_WEEK,
        )
        self.booking = Booking.objects.create(
            service=self.service,
            buyer=self.buyer,
            brief="Please prepare the design package.",
            quoted_amount=Decimal("250.00"),
            status=Booking.Status.IN_PROGRESS,
        )

    def test_provider_delivers_file_and_link_then_client_reviews(self):
        self.client.force_login(self.provider)
        delivery_response = self.client.post(
            reverse("booking_delivery_submit", args=[self.booking.pk]),
            {
                "delivery_file": SimpleUploadedFile(
                    "final-package.zip",
                    b"project archive",
                    content_type="application/zip",
                ),
                "delivery_link": "https://example.com/final-package",
                "delivery_note": "The source files are included in the archive.",
            },
        )

        self.assertRedirects(delivery_response, f"{reverse('dashboard')}#orders")
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.DELIVERED)
        self.assertTrue(self.booking.delivery_file)
        self.assertTrue(self.booking.delivered_at)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.buyer,
                booking=self.booking,
                kind=Notification.Kind.PROJECT_DELIVERY,
            ).exists()
        )

        self.client.force_login(self.buyer)
        orders_response = self.client.get(reverse("client"))
        self.assertContains(orders_response, "Project delivery")
        self.assertContains(orders_response, "Download project file")
        self.assertContains(orders_response, "https://example.com/final-package")
        self.assertContains(orders_response, "Confirm completion and submit review")

        file_response = self.client.get(
            reverse("booking_delivery_download", args=[self.booking.pk])
        )
        self.assertEqual(file_response.status_code, 200)
        self.assertEqual(b"".join(file_response.streaming_content), b"project archive")

        review_response = self.client.post(
            reverse("booking_review_submit", args=[self.booking.pk]),
            {"rating": "5", "comment": "Excellent work and a clear handoff."},
        )
        self.assertRedirects(review_response, f"{reverse('client')}#orders")
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.COMPLETED)
        review = Review.objects.get(booking=self.booking)
        self.assertEqual(review.rating, 5)
        self.assertEqual(review.comment, "Excellent work and a clear handoff.")
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.provider,
                booking=self.booking,
                kind=Notification.Kind.REVIEW_RECEIVED,
            ).exists()
        )

        profile_response = self.client.get(
            reverse("provider_profile", args=[self.provider.username])
        )
        self.assertContains(profile_response, "5.0 out of 5")
        self.assertContains(profile_response, "Excellent work and a clear handoff.")

    def test_delivery_requires_a_file_or_http_link(self):
        self.client.force_login(self.provider)

        response = self.client.post(
            reverse("booking_delivery_submit", args=[self.booking.pk]),
            {"delivery_note": "No attachment or link."},
        )

        self.assertRedirects(response, f"{reverse('dashboard')}#orders")
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.IN_PROGRESS)
        self.assertFalse(self.booking.delivery_file)
        self.assertFalse(self.booking.delivery_link)

        invalid_link_response = self.client.post(
            reverse("booking_delivery_submit", args=[self.booking.pk]),
            {"delivery_link": "javascript:alert(1)"},
        )
        self.booking.refresh_from_db()
        self.assertRedirects(invalid_link_response, f"{reverse('dashboard')}#orders")
        self.assertEqual(self.booking.status, Booking.Status.IN_PROGRESS)

    def test_delivery_accepts_a_file_or_a_link_individually(self):
        self.client.force_login(self.provider)
        file_response = self.client.post(
            reverse("booking_delivery_submit", args=[self.booking.pk]),
            {
                "delivery_file": SimpleUploadedFile(
                    "final-only.zip",
                    b"file-only delivery",
                    content_type="application/zip",
                ),
            },
        )
        self.assertRedirects(file_response, f"{reverse('dashboard')}#orders")
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.DELIVERED)
        self.assertTrue(self.booking.delivery_file)
        self.assertFalse(self.booking.delivery_link)

        another_buyer = get_user_model().objects.create_user(
            username="link-only-buyer",
            email="link-only-buyer@example.com",
            password="test-password",
        )
        link_booking = Booking.objects.create(
            service=self.service,
            buyer=another_buyer,
            brief="Please prepare the linked project.",
            quoted_amount=Decimal("250.00"),
            status=Booking.Status.IN_PROGRESS,
        )
        link_response = self.client.post(
            reverse("booking_delivery_submit", args=[link_booking.pk]),
            {"delivery_link": "https://example.com/link-only"},
        )
        self.assertRedirects(link_response, f"{reverse('dashboard')}#orders")
        link_booking.refresh_from_db()
        self.assertEqual(link_booking.status, Booking.Status.DELIVERED)
        self.assertFalse(link_booking.delivery_file)
        self.assertEqual(link_booking.delivery_link, "https://example.com/link-only")

    def test_only_booking_participants_can_download_deliverables(self):
        self.booking.delivery_link = "https://example.com/final"
        self.booking.delivery_file = "deliveries/test/final.zip"
        self.booking.status = Booking.Status.DELIVERED
        self.booking.save(
            update_fields=("delivery_link", "delivery_file", "status", "updated_at")
        )
        other_user = get_user_model().objects.create_user(
            username="delivery-outsider",
            email="delivery-outsider@example.com",
            password="test-password",
        )
        self.client.force_login(other_user)

        response = self.client.get(
            reverse("booking_delivery_download", args=[self.booking.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_review_is_only_available_after_delivery(self):
        self.client.force_login(self.buyer)

        response = self.client.post(
            reverse("booking_review_submit", args=[self.booking.pk]),
            {"rating": "4", "comment": "Good work."},
        )

        self.assertRedirects(response, f"{reverse('client')}#orders")
        self.assertFalse(Review.objects.filter(booking=self.booking).exists())
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.IN_PROGRESS)
