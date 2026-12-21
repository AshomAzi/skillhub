from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from client_dashboard.models import UserProfile
from dashboard.models import Booking, ProviderContact, Review, Service, ServiceReport


class ProviderProfileTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.provider = user_model.objects.create_user(
            username="provider",
            first_name="Pat",
            last_name="Provider",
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
            title="Accessible website design",
            category=Service.Category.TECH,
            description="A public description of the service.",
            amount="250",
            billing=Service.Billing.PER_PROJECT,
            delivery=Service.Delivery.ONE_WEEK,
        )
        ProviderContact.objects.create(user=self.provider, phone="+1 555 0100")

    def test_service_listing_links_provider_name_to_public_profile(self):
        response = self.client.get(reverse("home"))

        self.assertContains(
            response,
            reverse("provider_profile", args=[self.provider.username]),
        )
        self.assertContains(response, self.provider.username)

    def test_switch_to_provider_is_inside_the_avatar_menu(self):
        self.client.force_login(self.buyer)

        response = self.client.get(reverse("home"))

        self.assertContains(
            response,
            '<div class="profile-menu-list" id="profile-menu-list" role="menu" hidden>',
        )
        self.assertContains(response, "Switch to provider")
        self.assertNotContains(response, "shared-role-switch-button")

    def test_authenticated_clients_can_save_services_from_marketplace_and_detail(self):
        self.client.force_login(self.buyer)

        marketplace_response = self.client.get(reverse("home"))
        self.assertContains(
            marketplace_response,
            reverse("saved_service_toggle", args=[self.service.pk]),
        )
        self.assertContains(marketplace_response, 'aria-pressed="false"')

        detail_response = self.client.get(
            reverse("service_detail", args=[self.service.pk])
        )
        self.assertContains(detail_response, "Save this service")

    def test_get_started_links_to_service_creation_or_login_with_return_path(self):
        create_service_url = reverse("service_create")
        response = self.client.get(reverse("home"))

        self.assertContains(
            response,
            f'href="{reverse("login")}?next={create_service_url}"',
        )

        self.client.force_login(self.provider)
        response = self.client.get(reverse("home"))

        self.assertContains(response, f'href="{create_service_url}"')

    def test_profile_pictures_appear_in_marketplace_and_service_detail(self):
        provider_profile = UserProfile.objects.create(
            user=self.provider,
            photo="profile-pictures/provider.png",
        )
        buyer_profile = UserProfile.objects.create(
            user=self.buyer,
            photo="profile-pictures/buyer.png",
        )
        self.client.force_login(self.buyer)

        marketplace_response = self.client.get(reverse("home"))

        self.assertContains(marketplace_response, provider_profile.photo.url)
        self.assertContains(marketplace_response, buyer_profile.photo.url)

        detail_response = self.client.get(
            reverse("service_detail", args=[self.service.pk])
        )
        self.assertContains(detail_response, provider_profile.photo.url)

        profile_response = self.client.get(
            reverse("provider_profile", args=[self.provider.username])
        )
        self.assertContains(profile_response, provider_profile.photo.url)

    def test_public_provider_profile_shows_name_and_active_services_only(self):
        Service.objects.create(
            owner=self.provider,
            title="Paused private listing",
            category=Service.Category.TECH,
            description="Not currently available.",
            amount="100",
            billing=Service.Billing.PER_SERVICE,
            delivery=Service.Delivery.ONE_DAY,
            visibility=Service.Visibility.PAUSED,
        )

        response = self.client.get(
            reverse("provider_profile", args=[self.provider.username])
        )

        self.assertContains(response, "Pat Provider")
        self.assertContains(response, self.service.title)
        self.assertNotContains(response, "Paused private listing")
        self.assertNotContains(response, self.provider.email)
        self.assertNotContains(response, "+1 555 0100")

    def test_provider_profile_shows_completed_work_count_instead_of_review_count(self):
        completed_booking = Booking.objects.create(
            service=self.service,
            buyer=self.buyer,
            brief="Complete the first website project.",
            quoted_amount=Decimal("250.00"),
            status=Booking.Status.COMPLETED,
        )
        another_buyer = get_user_model().objects.create_user(
            username="another-buyer",
            email="another-buyer@example.com",
            password="test-password",
        )
        Booking.objects.create(
            service=self.service,
            buyer=another_buyer,
            brief="Complete another website project.",
            quoted_amount=Decimal("250.00"),
            status=Booking.Status.COMPLETED,
        )
        Booking.objects.create(
            service=self.service,
            buyer=another_buyer,
            brief="This project is still in progress.",
            quoted_amount=Decimal("250.00"),
            status=Booking.Status.IN_PROGRESS,
        )
        Review.objects.create(
            booking=completed_booking,
            rating=4,
            comment="A great result.",
        )

        response = self.client.get(
            reverse("provider_profile", args=[self.provider.username])
        )

        self.assertContains(response, "4.0 out of 5 average rating")
        self.assertContains(response, "2 works completed")
        self.assertNotContains(response, "from 1 client review")

    def test_contact_is_visible_on_profile_only_after_an_accepted_booking(self):
        self.client.force_login(self.buyer)
        booking = Booking.objects.create(
            service=self.service,
            buyer=self.buyer,
            brief="Please design an accessible website.",
            quoted_amount=Decimal("250.00"),
            status=Booking.Status.PENDING,
        )
        profile_url = reverse("provider_profile", args=[self.provider.username])

        pending_response = self.client.get(profile_url)
        self.assertNotContains(pending_response, self.provider.email)
        self.assertNotContains(pending_response, "+1 555 0100")

        booking.status = Booking.Status.IN_PROGRESS
        booking.save(update_fields=("status",))
        accepted_response = self.client.get(profile_url)

        self.assertContains(accepted_response, self.provider.email)
        self.assertContains(accepted_response, "+1 555 0100")
        self.assertContains(accepted_response, self.service.title)

    def test_another_user_cannot_see_provider_contact_after_booking_acceptance(self):
        other_buyer = get_user_model().objects.create_user(
            username="other",
            email="other@example.com",
            password="test-password",
        )
        Booking.objects.create(
            service=self.service,
            buyer=self.buyer,
            brief="Please design an accessible website.",
            quoted_amount=Decimal("250.00"),
            status=Booking.Status.IN_PROGRESS,
        )
        self.client.force_login(other_buyer)

        response = self.client.get(
            reverse("provider_profile", args=[self.provider.username])
        )

        self.assertNotContains(response, self.provider.email)
        self.assertNotContains(response, "+1 555 0100")

    def test_marketplace_search_and_category_filters_work(self):
        writing_service = Service.objects.create(
            owner=self.provider,
            title="Research writing",
            category=Service.Category.WRITING_RESEARCH,
            description="Research and writing assistance.",
            amount="100",
            billing=Service.Billing.PER_SERVICE,
            delivery=Service.Delivery.ONE_DAY,
        )

        search_response = self.client.get(reverse("home"), {"q": "accessible"})
        category_response = self.client.get(
            reverse("home"),
            {"category": Service.Category.WRITING_RESEARCH},
        )

        self.assertContains(search_response, self.service.title)
        self.assertNotContains(search_response, writing_service.title)
        self.assertContains(category_response, writing_service.title)
        self.assertNotContains(category_response, self.service.title)

    def test_clear_filters_links_to_the_unfiltered_marketplace(self):
        response = self.client.get(
            reverse("home"),
            {"q": "accessible", "category": Service.Category.TECH, "min_price": "100"},
        )

        self.assertContains(
            response,
            f'<a class="btn btn-outline" id="clear-filters" href="{reverse("home")}#services">Clear filters</a>',
        )

    def test_marketplace_price_and_delivery_filters_work(self):
        quick_service = Service.objects.create(
            owner=self.provider,
            title="Quick design",
            category=Service.Category.TECH,
            description="A quick design service.",
            amount="200",
            billing=Service.Billing.PER_SERVICE,
            delivery=Service.Delivery.ONE_DAY,
        )

        response = self.client.get(
            reverse("home"),
            {"min_price": "150", "max_price": "300", "delivery_days": "1"},
        )

        self.assertContains(response, quick_service.title)
        self.assertNotContains(response, self.service.title)

    def test_marketplace_defaults_to_most_completed_bookings_but_filters_use_newest_order(self):
        newer_service = Service.objects.create(
            owner=self.provider,
            title="Newer website design",
            category=Service.Category.TECH,
            description="A newer website design service.",
            amount="300",
            billing=Service.Billing.PER_PROJECT,
            delivery=Service.Delivery.ONE_WEEK,
        )
        newer_service.created_at = timezone.now() + timedelta(days=1)
        newer_service.save(update_fields=("created_at",))
        for _ in range(2):
            Booking.objects.create(
                service=self.service,
                buyer=self.buyer,
                brief="Complete this website design.",
                quoted_amount=Decimal("250.00"),
                status=Booking.Status.COMPLETED,
            )

        default_response = self.client.get(reverse("home"))
        filtered_response = self.client.get(reverse("home"), {"q": "website"})

        self.assertEqual(default_response.context["services"][0].pk, self.service.pk)
        self.assertEqual(filtered_response.context["services"][0].pk, newer_service.pk)

    def test_marketplace_paginates_twenty_one_services_and_preserves_filters(self):
        single_page_response = self.client.get(reverse("home"))
        self.assertNotContains(single_page_response, 'class="service-pagination"')

        for number in range(21):
            Service.objects.create(
                owner=self.provider,
                title=f"Service listing {number}",
                category=Service.Category.TECH,
                description=f"Service description {number}.",
                amount="100",
                billing=Service.Billing.PER_SERVICE,
                delivery=Service.Delivery.ONE_DAY,
            )

        first_page = self.client.get(
            reverse("home"),
            {"category": Service.Category.TECH},
        )

        self.assertEqual(len(first_page.context["services"]), 21)
        self.assertEqual(first_page.context["page_obj"].paginator.count, 22)
        self.assertContains(first_page, '?category=tech&amp;page=2#services')
        self.assertContains(first_page, 'loading="lazy"')

        second_page = self.client.get(
            reverse("home"),
            {"category": Service.Category.TECH, "page": "2"},
        )

        self.assertEqual(len(second_page.context["services"]), 1)
        self.assertContains(second_page, '?category=tech&amp;page=1#services')

    def test_invalid_marketplace_filters_do_not_raise_server_error(self):
        response = self.client.get(
            reverse("home"),
            {"min_price": "not-a-price", "max_price": "50"},
        )

        self.assertEqual(response.status_code, 200)

    def test_anonymous_user_can_submit_a_service_report(self):
        response = self.client.post(
            reverse("service_report", args=[self.service.pk]),
            {
                "reason": ServiceReport.Reason.SUSPECTED_FRAUD,
                "details": "The listing contains suspicious claims.",
            },
        )

        report = ServiceReport.objects.get()
        self.assertRedirects(
            response,
            reverse("service_detail", args=[self.service.pk]),
        )
        self.assertEqual(report.service, self.service)
        self.assertEqual(report.service_title, self.service.title)
        self.assertIsNone(report.reporter)
        self.assertEqual(report.status, ServiceReport.Status.PENDING)

    def test_signed_in_user_is_recorded_as_service_reporter(self):
        self.client.force_login(self.buyer)

        response = self.client.post(
            reverse("service_report", args=[self.service.pk]),
            {"reason": ServiceReport.Reason.OTHER, "details": ""},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(ServiceReport.objects.get().reporter, self.buyer)

    def test_invalid_service_report_is_not_saved(self):
        response = self.client.post(
            reverse("service_report", args=[self.service.pk]),
            {"reason": "not-a-valid-reason", "details": ""},
        )

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "Select a valid choice", status_code=400)
        self.assertContains(
            response,
            '<details class="service-report-section" open>',
            status_code=400,
        )
        self.assertFalse(ServiceReport.objects.exists())
