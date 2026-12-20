from decimal import Decimal
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.http import FileResponse, Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from .forms import (
    DeliverySubmissionForm,
    ProviderContactForm,
    ReviewForm,
    ServiceForm,
    validate_service_images,
)
from .models import (
    Booking,
    ChatMessage,
    Notification,
    ProviderContact,
    Review,
    Service,
    ServiceImage,
)
from .notifications import create_notification, notification_context
from client_dashboard.models import UserProfile


def _dashboard_context(
    user,
    service_form=None,
    image_error="",
    open_service_dialog=False,
    editing_service=None,
):
    services = Service.objects.filter(owner=user).prefetch_related("images")
    bookings = Booking.objects.filter(
        service__owner=user
    ).select_related("buyer", "service", "review")
    completed_bookings = bookings.filter(status=Booking.Status.COMPLETED)
    open_bookings = bookings.filter(status__in=Booking.ACTIVE_STATUSES)
    provider_contact = ProviderContact.objects.filter(user=user).first()
    user_profile = UserProfile.objects.filter(user=user).first()
    profile_fields = (user.first_name, user.last_name, user.email)
    completed_profile_fields = sum(bool(value.strip()) for value in profile_fields)
    completed_profile_fields += bool(user_profile and user_profile.photo)
    return {
        **notification_context(user),
        "services": services,
        "bookings": open_bookings,
        "booking_history": bookings.exclude(status__in=Booking.ACTIVE_STATUSES),
        "accepted_statuses": Booking.ACCEPTED_STATUSES,
        "provider_contact": provider_contact,
        "user_profile": user_profile,
        "active_service_count": services.filter(
            visibility=Service.Visibility.ACTIVE
        ).count(),
        "profile_completion": round(
            completed_profile_fields * 100 / (len(profile_fields) + 1)
        ),
        "pending_order_count": bookings.filter(status=Booking.Status.PENDING).count(),
        "completed_job_count": completed_bookings.count(),
        "total_earned": completed_bookings.aggregate(total=Sum("quoted_amount"))["total"]
        or Decimal("0.00"),
        "pending_earnings": open_bookings.aggregate(total=Sum("quoted_amount"))["total"]
        or Decimal("0.00"),
        "service_categories": Service.Category.choices,
        "billing_options": Service.Billing.choices,
        "delivery_options": Service.Delivery.choices,
        "visibility_options": Service.Visibility.choices,
        "service_form": service_form if service_form is not None else ServiceForm(),
        "image_error": image_error,
        "open_service_dialog": open_service_dialog,
        "editing_service": editing_service,
    }


@login_required(login_url="login")
def dashboard(request):
    return render(request, "dashboard.html", _dashboard_context(request.user))


@login_required(login_url="login")
def booking_chat(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related("service", "buyer"),
        Q(buyer=request.user) | Q(service__owner=request.user),
        pk=booking_id,
        status__in=Booking.ACCEPTED_STATUSES,
    )
    messages = list(
        ChatMessage.objects.filter(booking=booking)
        .select_related("sender")
        .order_by("-created_at", "-pk")[:100]
    )
    messages.reverse()
    return render(
        request,
        "booking_chat.html",
        {
            **notification_context(request.user),
            "booking": booking,
            "chat_messages": messages,
        },
    )


@login_required(login_url="login")
@require_POST
def mark_notifications_read(request):
    Notification.objects.filter(
        recipient=request.user,
        is_read=False,
    ).update(is_read=True)
    if "application/json" in request.headers.get("Accept", ""):
        return JsonResponse({"success": True, "unread_count": 0})

    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect("dashboard")


@login_required(login_url="login")
@require_POST
def submit_booking_delivery(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related("buyer", "service"),
        pk=booking_id,
        service__owner=request.user,
    )
    if booking.status != Booking.Status.IN_PROGRESS:
        messages.error(request, "Only in-progress projects can be delivered.")
        return redirect(f"{reverse('dashboard')}#orders")

    form = DeliverySubmissionForm(request.POST, request.FILES, instance=booking)
    if not form.is_valid():
        errors = "; ".join(
            error
            for field_errors in form.errors.values()
            for error in field_errors
        )
        messages.error(request, errors)
        return redirect(f"{reverse('dashboard')}#orders")

    with transaction.atomic():
        booking = form.save(commit=False)
        booking.status = Booking.Status.DELIVERED
        booking.delivered_at = timezone.now()
        booking.save(
            update_fields=(
                "delivery_file",
                "delivery_link",
                "delivery_note",
                "status",
                "delivered_at",
                "updated_at",
            )
        )
        provider_name = (
            booking.service.owner.get_full_name() or booking.service.owner.username
        )
        create_notification(
            recipient=booking.buyer,
            actor=request.user,
            booking=booking,
            kind=Notification.Kind.PROJECT_DELIVERY,
            message=f"{provider_name} delivered your project: {booking.service.title}.",
        )

    messages.success(request, "Your project delivery was sent to the client.")
    return redirect(f"{reverse('dashboard')}#orders")


@login_required(login_url="login")
@require_POST
def submit_booking_review(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related("buyer", "service"),
        pk=booking_id,
        buyer=request.user,
    )
    if booking.status != Booking.Status.DELIVERED:
        messages.error(request, "You can review a project after its delivery.")
        return redirect(f"{reverse('client')}#orders")
    if Review.objects.filter(booking=booking).exists():
        messages.info(request, "You have already reviewed this project.")
        return redirect(f"{reverse('client')}#orders")

    form = ReviewForm(request.POST)
    if not form.is_valid():
        messages.error(
            request,
            "Choose a rating from 1 to 5 and write a review of 1,000 characters or fewer.",
        )
        return redirect(f"{reverse('client')}#orders")

    try:
        with transaction.atomic():
            booking = Booking.objects.select_for_update().select_related(
                "buyer", "service"
            ).get(pk=booking.pk)
            if booking.status != Booking.Status.DELIVERED:
                messages.error(request, "This project is no longer awaiting a review.")
                return redirect(f"{reverse('client')}#orders")

            review = form.save(commit=False)
            review.booking = booking
            review.save()
            booking.status = Booking.Status.COMPLETED
            booking.save(update_fields=("status", "updated_at"))
            reviewer_name = request.user.get_full_name() or request.user.username
            create_notification(
                recipient=booking.service.owner,
                actor=request.user,
                booking=booking,
                kind=Notification.Kind.REVIEW_RECEIVED,
                message=f"{reviewer_name} reviewed your project: {booking.service.title}.",
            )
    except IntegrityError:
        if not Review.objects.filter(booking_id=booking_id).exists():
            raise
        messages.info(request, "You have already reviewed this project.")
        return redirect(f"{reverse('client')}#orders")

    messages.success(request, "Your review was submitted. Thank you!")
    return redirect(f"{reverse('client')}#orders")


@login_required(login_url="login")
def download_booking_delivery(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.filter(
            Q(buyer=request.user) | Q(service__owner=request.user),
            status__in=(Booking.Status.DELIVERED, Booking.Status.COMPLETED),
        ),
        pk=booking_id,
    )
    if not booking.delivery_file or not booking.delivery_file.storage.exists(
        booking.delivery_file.name
    ):
        raise Http404

    return FileResponse(
        booking.delivery_file.open("rb"),
        as_attachment=True,
        filename=Path(booking.delivery_file.name).name,
        content_type="application/octet-stream",
    )


@login_required(login_url="login")
@require_POST
def update_provider_contact(request):
    provider_contact = ProviderContact.objects.filter(user=request.user).first()
    contact_form = ProviderContactForm(request.POST, instance=provider_contact)
    if not contact_form.is_valid():
        messages.error(request, contact_form.errors["phone"][0])
        return redirect(f"{reverse('dashboard')}#profile")

    provider_contact = contact_form.save(commit=False)
    provider_contact.user = request.user
    provider_contact.save()
    messages.success(request, "Your phone number was saved.")
    return redirect(f"{reverse('dashboard')}#profile")


@login_required(login_url="login")
@require_POST
def update_booking_status(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related("service"),
        pk=booking_id,
        service__owner=request.user,
    )
    if booking.status != Booking.Status.PENDING:
        messages.error(request, "Only pending booking requests can be accepted or rejected.")
        return redirect(f"{reverse('dashboard')}#orders")

    action = request.POST.get("action")
    if action == "accept":
        booking.status = Booking.Status.IN_PROGRESS
        message = "You accepted the booking request."
    elif action == "reject":
        booking.status = Booking.Status.DECLINED
        message = "You rejected the booking request."
    else:
        return HttpResponseBadRequest("Choose whether to accept or reject this booking.")

    booking.save(update_fields=("status", "updated_at"))
    messages.success(request, message)
    return redirect(f"{reverse('dashboard')}#orders")


@login_required(login_url="login")
@require_http_methods(["GET", "POST"])
def create_service(request):
    if request.method == "GET":
        return render(
            request,
            "dashboard.html",
            _dashboard_context(request.user, open_service_dialog=True),
        )

    service_form = ServiceForm(request.POST)
    form_is_valid = service_form.is_valid()
    images = request.FILES.getlist("images")
    image_error = validate_service_images(images)

    if form_is_valid and not image_error:
        with transaction.atomic():
            service = service_form.save(commit=False)
            service.owner = request.user
            service.save()
            for image in images:
                ServiceImage.objects.create(service=service, image=image)

        messages.success(request, "Your service was created.")
        return redirect(f"{reverse('dashboard')}#services")

    return render(
        request,
        "dashboard.html",
        _dashboard_context(
            request.user,
            service_form=service_form,
            image_error=image_error,
            open_service_dialog=True,
        ),
        status=400,
    )


@login_required(login_url="login")
@require_http_methods(["GET", "POST"])
def edit_service(request, service_id):
    service = get_object_or_404(Service, pk=service_id, owner=request.user)

    if request.method == "GET":
        return render(
            request,
            "dashboard.html",
            _dashboard_context(
                request.user,
                service_form=ServiceForm(instance=service),
                open_service_dialog=True,
                editing_service=service,
            ),
        )

    service_form = ServiceForm(request.POST, instance=service)
    form_is_valid = service_form.is_valid()
    images = request.FILES.getlist("images")
    image_error = validate_service_images(images, required=False)

    if form_is_valid and not image_error:
        with transaction.atomic():
            service_form.save()
            if images:
                previous_images = list(service.images.all())
                service.images.all().delete()
                for previous_image in previous_images:
                    transaction.on_commit(
                        lambda image=previous_image: image.image.delete(save=False)
                    )
            for image in images:
                ServiceImage.objects.create(service=service, image=image)

        messages.success(request, "Your service was updated.")
        return redirect(f"{reverse('dashboard')}#services")

    return render(
        request,
        "dashboard.html",
        _dashboard_context(
            request.user,
            service_form=service_form,
            image_error=image_error,
            open_service_dialog=True,
            editing_service=service,
        ),
        status=400,
    )


@login_required(login_url="login")
@require_POST
def delete_service(request, service_id):
    service = get_object_or_404(Service, pk=service_id, owner=request.user)
    image_files = [image.image for image in service.images.all()]

    with transaction.atomic():
        service.delete()
        for image_file in image_files:
            if image_file.name:
                transaction.on_commit(
                    lambda file=image_file: file.delete(save=False)
                )

    messages.success(request, "Your service was deleted.")
    return redirect(f"{reverse('dashboard')}#services")