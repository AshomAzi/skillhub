from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin


User = get_user_model()
admin.site.unregister(User)


@admin.register(User)
class SkillHubUserAdmin(DjangoUserAdmin):
    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "is_active",
        "is_staff",
        "date_joined",
    )
    list_filter = ("is_active", "is_staff", "is_superuser", "groups")
    search_fields = ("username", "email", "first_name", "last_name")
    actions = ("activate_accounts", "deactivate_accounts")

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Activate selected accounts")
    def activate_accounts(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(
            request,
            f"Activated {updated} account(s).",
            messages.SUCCESS,
        )

    @admin.action(description="Deactivate selected non-superuser accounts")
    def deactivate_accounts(self, request, queryset):
        updated = queryset.filter(is_superuser=False).update(is_active=False)
        self.message_user(
            request,
            f"Deactivated {updated} account(s). Superuser accounts were skipped.",
            messages.SUCCESS,
        )
