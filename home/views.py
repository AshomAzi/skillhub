from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from dashboard.forms import BookingForm
from dashboard.models import (
    Booking,
    Notification,
    ProviderContact,
    Review,
    Service,
    ServiceReport,
)
from dashboard.notifications import create_notification, notification_context
from client_dashboard.models import SavedService, UserProfile
from .forms import MarketplaceFilterForm, ServiceReportForm

def home(request):
    filters = MarketplaceFilterForm(request.GET)
    services = Service.objects.filter(
        visibility=Service.Visibility.ACTIVE
    ).select_related("owner").prefetch_related("images")
    filter_values = filters.cleaned_data if filters.is_valid() else {}
    query = filter_values.get("q", "").strip()
    category = filter_values.get("category")
    minimum = filter_values.get("min_price")
    maximum = filter_values.get("max_price")
    delivery_days = filter_values.get("delivery_days")

    if query:
        services = services.filter(
            Q(title__icontains=query) | Q(description__icontains=query)
        )
    if category:
        services = services.filter(category=category)
    if minimum is not None:
        services = services.filter(amount__gte=minimum)
    if maximum is not None:
        services = services.filter(amount__lte=maximum)
    if delivery_days and delivery_days != "all":
        delivery_ranks = {
            Service.Delivery.ONE_DAY: 1,
            Service.Delivery.TWO_TO_THREE_DAYS: 3,
            Service.Delivery.FIVE_DAYS: 5,
            Service.Delivery.ONE_WEEK: 7,
            Service.Delivery.TWO_WEEKS: 14,
        }
        selected_days = int(delivery_days)
        eligible_deliveries = [
            delivery
            for delivery, days in delivery_ranks.items()
            if days <= selected_days
        ]
        services = services.filter(delivery__in=eligible_deliveries)

    filters_applied = bool(
        query
        or category
        or minimum is not None
        or maximum is not None
        or (delivery_days and delivery_days != "all")
    )
    if not filters_applied:
        services = services.annotate(
            completed_booking_count=Count(
                "bookings",
                filter=Q(bookings__status=Booking.Status.COMPLETED),
            )
        ).order_by("-completed_booking_count", "-created_at", "-pk")

    page_obj = Paginator(services, 21).get_page(request.GET.get("page"))
    services = list(page_obj.object_list)
    pagination_query = request.GET.copy()
    pagination_query.pop("page", None)
    pagination_query = pagination_query.urlencode()
    saved_service_ids = set()
    if request.user.is_authenticated:
        saved_service_ids = set(
            SavedService.objects.filter(
                user=request.user,
                service_id__in=[service.pk for service in services],
            ).values_list("service_id", flat=True)
        )
    owner_profile_pictures = {
        profile.user_id: profile.photo
        for profile in UserProfile.objects.filter(
            user_id__in={service.owner_id for service in services}
        ).exclude(photo="")
    }
    for service in services:
        service.owner_profile_picture = owner_profile_pictures.get(service.owner_id)
        service.is_saved = service.pk in saved_service_ids

    user_profile = (
        UserProfile.objects.filter(user=request.user).first()
        if request.user.is_authenticated
        else None
    )
    return render(
        request,
        "index.html",
        {
            **notification_context(request.user),
            "services": services,
            "page_obj": page_obj,
            "pagination_query": pagination_query,
            "user_profile": user_profile,
            "marketplace_form": filters,
            "selected_category": category or "",
            "search_query": query,
        },
    )


def _service_detail_context(request, service, booking_form=None, report_form=None):
    active_booking = None
    accepted_booking = None
    provider_contact = None
    service_is_saved = False
    if request.user.is_authenticated:
        service_is_saved = SavedService.objects.filter(
            user=request.user,
            service=service,
        ).exists()
        buyer_bookings = Booking.objects.filter(
            service=service,
            buyer=request.user,
        )
        active_booking = buyer_bookings.filter(status__in=Booking.ACTIVE_STATUSES).first()
        accepted_booking = buyer_bookings.filter(
            status__in=Booking.ACCEPTED_STATUSES
        ).first()
        if accepted_booking:
            provider_contact = ProviderContact.objects.filter(user=service.owner).first()

    service_owner_profile = UserProfile.objects.filter(user=service.owner).first()
    return {
        **notification_context(request.user),
        "service": service,
        "service_is_saved": service_is_saved,
        "service_owner_profile": service_owner_profile,
        "service_is_active": service.visibility == Service.Visibility.ACTIVE,
        "booking_form": booking_form if booking_form is not None else BookingForm(),
        "report_form": report_form if report_form is not None else ServiceReportForm(),
        "active_booking": active_booking,
        "accepted_booking": accepted_booking,
        "provider_contact": provider_contact,
    }


def service_detail(request, service_id):
    service = get_object_or_404(
        Service.objects.select_related("owner")
        .prefetch_related("images"),
        pk=service_id,
    )
    if service.visibility != Service.Visibility.ACTIVE:
        can_view_private_service = request.user.is_authenticated and (
            Booking.objects.filter(service=service, buyer=request.user).exists()
        )
        if not can_view_private_service:
            raise Http404

    return render(
        request,
        "service_detail.html",
        _service_detail_context(request, service),
    )


@require_POST
def report_service(request, service_id):
    service = get_object_or_404(
        Service.objects.select_related("owner").prefetch_related("images"),
        pk=service_id,
    )
    if service.visibility != Service.Visibility.ACTIVE:
        can_view_private_service = request.user.is_authenticated and (
            Booking.objects.filter(service=service, buyer=request.user).exists()
        )
        if not can_view_private_service:
            raise Http404

    report_form = ServiceReportForm(request.POST)
    if report_form.is_valid():
        report = report_form.save(commit=False)
        report.service = service
        report.service_title = service.title
        if request.user.is_authenticated:
            report.reporter = request.user
        report.save()
        messages.success(request, "Thank you. Your report has been sent for review.")
        return redirect("service_detail", service_id=service.pk)

    return render(
        request,
        "service_detail.html",
        _service_detail_context(request, service, report_form=report_form),
        status=400,
    )


def provider_profile(request, username):
    user_model = get_user_model()
    provider = get_object_or_404(
        user_model._default_manager,
        username__iexact=username,
    )
    services = Service.objects.filter(
        owner=provider,
        visibility=Service.Visibility.ACTIVE,
    ).prefetch_related("images")

    accepted_booking = None
    provider_contact = None
    if request.user.is_authenticated:
        accepted_booking = Booking.objects.filter(
            service__owner=provider,
            buyer=request.user,
            status__in=Booking.ACCEPTED_STATUSES,
        ).select_related("service").first()
        if accepted_booking:
            provider_contact = ProviderContact.objects.filter(user=provider).first()

    display_name = provider.get_full_name().strip() or provider.get_username()
    profile_picture = UserProfile.objects.filter(user=provider).first()
    reviews = Review.objects.filter(
        booking__service__owner=provider
    ).select_related("booking", "booking__buyer")
    average_rating = reviews.aggregate(average_rating=Avg("rating"))["average_rating"]
    completed_work_count = Booking.objects.filter(
        service__owner=provider,
        status=Booking.Status.COMPLETED,
    ).count()
    return render(
        request,
        "provider_profile.html",
        {
            **notification_context(request.user),
            "provider": provider,
            "profile_picture": profile_picture,
            "display_name": display_name,
            "services": services,
            "accepted_booking": accepted_booking,
            "provider_contact": provider_contact,
            "reviews": reviews,
            "average_rating": average_rating,
            "completed_work_count": completed_work_count,
        },
    )


@login_required(login_url="login")
@require_POST
def book_service(request, service_id):
    service = get_object_or_404(
        Service.objects.filter(visibility=Service.Visibility.ACTIVE).select_related("owner"),
        pk=service_id,
    )
    detail_url = reverse("service_detail", args=(service.pk,))

    if service.owner_id == request.user.pk:
        messages.error(request, "You cannot book your own service.")
        return redirect(detail_url)

    if Booking.objects.filter(
        service=service,
        buyer=request.user,
        status__in=Booking.ACTIVE_STATUSES,
    ).exists():
        messages.info(request, "You already have an active booking for this service.")
        return redirect(detail_url)

    booking_form = BookingForm(request.POST)
    if booking_form.is_valid():
        try:
            with transaction.atomic():
                booking = booking_form.save(commit=False)
                booking.service = service
                booking.buyer = request.user
                booking.quoted_amount = service.amount
                booking.save()
        except IntegrityError:
            if not Booking.objects.filter(
                service=service,
                buyer=request.user,
                status__in=Booking.ACTIVE_STATUSES,
            ).exists():
                raise
            messages.info(request, "You already have an active booking for this service.")
        else:
            buyer_name = request.user.get_full_name() or request.user.username
            create_notification(
                recipient=service.owner,
                actor=request.user,
                booking=booking,
                kind=Notification.Kind.BOOKING_REQUEST,
                message=f"New booking request from {buyer_name} for {service.title}.",
            )
            messages.success(request, "Your booking request has been sent to the provider.")
        return redirect(detail_url)

    service = get_object_or_404(
        Service.objects.filter(visibility=Service.Visibility.ACTIVE)
        .select_related("owner")
        .prefetch_related("images"),
        pk=service.pk,
    )
    return render(
        request,
        "service_detail.html",
        _service_detail_context(request, service, booking_form),
        status=400,
    )