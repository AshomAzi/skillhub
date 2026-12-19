from django.contrib.auth import get_user_model
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.shortcuts import redirect, render


def signup(request):
    if request.method != "POST":
        return render(request, "signup.html")

    user_model = get_user_model()
    firstname = request.POST.get("firstname", "").strip()
    lastname = request.POST.get("lastname", "").strip()
    username = request.POST.get("username", "").strip().lower()
    email = request.POST.get("email", "").strip().lower()
    password = request.POST.get("password", "")
    password2 = request.POST.get("confirm_password", "")
    field_errors = {}

    fields = {
        "firstname": firstname,
        "lastname": lastname,
        "username": username,
        "email": email,
        "password": password,
        "confirm_password": password2,
    }
    for field, value in fields.items():
        if not value:
            field_errors[field] = "This field is required."

    if password and password2 and password != password2:
        field_errors.setdefault("confirm_password", "Passwords do not match.")
    if "terms" not in request.POST:
        field_errors["terms"] = "Please accept the terms to create an account."

    user = user_model(
        username=username,
        email=email,
        first_name=firstname,
        last_name=lastname,
    )
    if username:
        try:
            user_model._meta.get_field("username").clean(username, user)
        except ValidationError as error:
            field_errors.setdefault("username", error.messages[0])

        if user_model.objects.filter(username__iexact=username).exists():
            field_errors.setdefault("username", "That username is already taken.")

    if email:
        try:
            validate_email(email)
        except ValidationError as error:
            field_errors.setdefault("email", error.messages[0])
        if "email" not in field_errors and user_model.objects.filter(email__iexact=email).exists():
            field_errors["email"] = "An account with that email address already exists."

    if not field_errors:
        user_model.objects.create_user(
            username=username,
            email=email,
            first_name=firstname,
            last_name=lastname,
            password=password,
        )
        messages.success(request, "Your account has been created. Please sign in.")
        return redirect("login")

    return render(request, "signup.html", {
        "field_errors": field_errors,
        "firstname": firstname,
        "lastname": lastname,
        "username": username,
        "email": email,
    })