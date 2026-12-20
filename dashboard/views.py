from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from .forms import ServiceForm, validate_service_images
from .models import Service, ServiceImage


def _dashboard_context(
    user,
    service_form=None,
    image_error="",
    open_service_dialog=False,
    editing_service=None,
):
    services = Service.objects.filter(owner=user).prefetch_related("images")
    return {
        "services": services,
        "active_service_count": services.filter(
            visibility=Service.Visibility.ACTIVE
        ).count(),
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
@require_POST
def create_service(request):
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