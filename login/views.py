from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login as auth_login, logout as auth_logout
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST


def login(request):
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
            return redirect("home")

        messages.error(request, "Email or password is incorrect.")
        return render(request, "signin.html", {
            "email": email,
            "remember": "remember" in request.POST,
        })

    return render(request, "signin.html")


@require_POST
def logout(request):
    auth_logout(request)
    return redirect("home")