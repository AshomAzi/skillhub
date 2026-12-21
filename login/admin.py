from django import forms
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _


class UsernameOrEmailAdminAuthenticationForm(AdminAuthenticationForm):
    username = forms.CharField(
        label=_("Username or email"),
        max_length=254,
        widget=forms.TextInput(attrs={"autofocus": True}),
    )

    def clean(self):
        identifier = self.cleaned_data.get("username")
        if identifier:
            user_model = get_user_model()
            try:
                user_model._default_manager.get_by_natural_key(identifier)
            except user_model.DoesNotExist:
                email_matches = list(
                    user_model._default_manager.filter(email__iexact=identifier)
                    .only(user_model.USERNAME_FIELD)[:2]
                )
                if len(email_matches) == 1:
                    self.cleaned_data["username"] = email_matches[0].get_username()

        return super().clean()


admin.site.login_form = UsernameOrEmailAdminAuthenticationForm
