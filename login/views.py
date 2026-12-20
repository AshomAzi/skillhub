from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login as auth_login, logout as auth_logout
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST


def login(request):
    next_url = request.POST.get("next") or request.GET.get("next", "")
    safe_next_url = (
        next_url
        if url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        )
        else ""
    )

    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        user_model = get_user_model()
        authenticated_user = None

        if email and password:
            try:
                user_with_email = user_model.objects.get(email__iexact=email)
            except (user_model.DoesNotExist, user_model.MultipleObjectsReturned):
                pass
            else:
                authenticated_user = authenticate(
                    request,
                    username=user_with_email.get_username(),
                    password=password,
                )

        if authenticated_user is not None:
            auth_login(request, authenticated_user)
            if "remember" not in request.POST:
                request.session.set_expiry(0)
            return redirect(safe_next_url or "home")

        messages.error(request, "Email or password is incorrect.")
        return render(request, "signin.html", {
            "email": email,
            "remember": "remember" in request.POST,
            "next": safe_next_url,
        })

    return render(request, "signin.html", {"next": safe_next_url})


@require_POST
def logout(request):
    auth_logout(request)
    return redirect("home")