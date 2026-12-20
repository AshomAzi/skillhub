from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import logout
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.db import transaction
from django.db.models import Prefetch
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods
from django.views.decorators.http import require_POST

from dashboard.forms import ProviderContactForm
from dashboard.models import Booking, ChatMessage, ProviderContact, Service
from dashboard.notifications import notification_context

from .forms import AccountSettingsForm, ProfilePictureForm
from .models import SavedService, UserProfile


@login_required(login_url="login")
def client(request):
    recent_chat_messages = (
        ChatMessage.objects.select_related("sender")
        .order_by("-created_at", "-pk")[:50]
    )
    bookings = list(
        Booking.objects.filter(buyer=request.user)
        .select_related("service", "service__owner", "review")
        .prefetch_related(
            Prefetch(
                "chat_messages",
                queryset=recent_chat_messages,
                to_attr="recent_chat_messages",
            )
        )
    )
    accepted_owner_ids = {
        booking.service.owner_id
        for booking in bookings
        if booking.status in Booking.ACCEPTED_STATUSES
    }
    provider_contacts = {
        contact.user_id: contact
        for contact in ProviderContact.objects.filter(user_id__in=accepted_owner_ids)
    }

    for booking in bookings:
        if booking.status in Booking.ACCEPTED_STATUSES:
            booking.provider_contact = provider_contacts.get(booking.service.owner_id)
            booking.recent_chat_messages.reverse()

    user_profile = UserProfile.objects.filter(user=request.user).first()
    saved_services = (
        SavedService.objects.filter(
            user=request.user,
            service__visibility=Service.Visibility.ACTIVE,
        )
        .select_related("service", "service__owner")
        .prefetch_related("service__images")
    )
    return render(
        request,
        "client-dashboard.html",
        {
            **notification_context(request.user),
            "bookings": bookings,
            "user_profile": user_profile,
            "recent_bookings": bookings[:4],
            "saved_services": saved_services,
            "saved_service_count": saved_services.count(),
            "accepted_statuses": Booking.ACCEPTED_STATUSES,
            "pending_booking_count": sum(
                booking.status == Booking.Status.PENDING for booking in bookings
            ),
            "active_booking_count": sum(
                booking.status in Booking.ACTIVE_STATUSES
                and booking.status != Booking.Status.PENDING
                for booking in bookings
            ),
            "delivered_booking_count": sum(
                booking.status == Booking.Status.DELIVERED for booking in bookings
            ),
        },
    )


@login_required(login_url="login")
@require_POST
def toggle_saved_service(request, service_id):
    service = get_object_or_404(Service, pk=service_id)
    action = request.POST.get("action")
    if action == "save":
        if service.visibility != Service.Visibility.ACTIVE:
            messages.error(request, "Only active services can be saved.")
        else:
            _, created = SavedService.objects.get_or_create(
                user=request.user,
                service=service,
            )
            if created:
                messages.success(request, "Service saved to your client dashboard.")
            else:
                messages.info(request, "This service is already in your saved list.")
    elif action == "remove":
        deleted, _ = SavedService.objects.filter(
            user=request.user,
            service=service,
        ).delete()
        if deleted:
            messages.success(request, "Service removed from your saved list.")
        else:
            messages.info(request, "This service was not in your saved list.")
    else:
        return HttpResponseBadRequest("Choose whether to save or remove this service.")

    next_url = request.POST.get("next", "")
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(reverse("service_detail", args=(service.pk,)))


@login_required(login_url="login")
@require_http_methods(["GET", "POST"])
def settings(request):
    account_form = AccountSettingsForm(instance=request.user)
    user_profile = UserProfile.objects.filter(user=request.user).first()
    profile_picture_form = ProfilePictureForm(
        instance=user_profile or UserProfile(user=request.user)
    )
    provider_contact = ProviderContact.objects.filter(user=request.user).first()
    contact_form = ProviderContactForm(instance=provider_contact)
    password_form = PasswordChangeForm(request.user)
    active_section = "profile"

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "save_account":
            account_form = AccountSettingsForm(request.POST, instance=request.user)
            profile_picture_form = ProfilePictureForm(
                request.POST,
                request.FILES,
                instance=user_profile or UserProfile(user=request.user),
            )
            account_form_is_valid = account_form.is_valid()
            profile_picture_form_is_valid = profile_picture_form.is_valid()
            if account_form_is_valid and profile_picture_form_is_valid:
                uploaded_photo = request.FILES.get("photo")
                previous_photo = (
                    user_profile.photo
                    if user_profile and user_profile.photo and uploaded_photo
                    else None
                )
                with transaction.atomic():
                    account_form.save()
                    if uploaded_photo:
                        user_profile = profile_picture_form.save(commit=False)
                        user_profile.user = request.user
                        user_profile.save()
                        if previous_photo:
                            transaction.on_commit(
                                lambda photo=previous_photo: photo.delete(save=False)
                            )
                messages.success(request, "Your account details were updated.")
                return redirect("settings")
        elif action == "save_contact":
            active_section = "contact"
            contact_form = ProviderContactForm(request.POST, instance=provider_contact)
            if contact_form.is_valid():
                provider_contact = contact_form.save(commit=False)
                provider_contact.user = request.user
                provider_contact.save()
                messages.success(request, "Your provider contact details were updated.")
                return redirect("settings")
        elif action == "change_password":
            active_section = "security"
            password_form = PasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, "Your password was changed.")
                return redirect("settings")
        else:
            messages.error(request, "Choose a valid settings action.")
            return redirect("settings")

    return render(
        request,
        "settings.html",
        {
            **notification_context(request.user),
            "account_form": account_form,
            "profile_picture_form": profile_picture_form,
            "user_profile": user_profile,
            "contact_form": contact_form,
            "password_form": password_form,
            "active_section": active_section,
        },
    )


@login_required(login_url="login")
@require_http_methods(["GET", "POST"])
def delete_account(request):
    if request.method == "GET":
        return render(request, "account_delete_confirm.html")

    if request.POST.get("confirm_delete") != "yes":
        return render(
            request,
            "account_delete_confirm.html",
            {"confirmation_error": "Confirm that you want to permanently delete your account."},
            status=400,
        )

    user = request.user
    logout(request)
    user.delete()
    messages.success(request, "Your SkillHub account has been deleted.")
    return redirect("home")
