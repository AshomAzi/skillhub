from django.contrib import admin, messages
from django.utils import timezone

from .models import ProviderContact, Service, ServiceImage


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "category", "amount", "visibility", "updated_at")
    list_filter = ("visibility", "category", "billing", "created_at")
    search_fields = ("title", "description", "owner__username", "owner__email")
    readonly_fields = ("created_at", "updated_at")
    actions = ("pause_services", "activate_services")

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.bookings.exists():
            return False
        return super().has_delete_permission(request, obj)

    @admin.action(description="Pause selected services")
    def pause_services(self, request, queryset):
        updated = queryset.exclude(visibility=Service.Visibility.PAUSED).update(
            visibility=Service.Visibility.PAUSED,
            updated_at=timezone.now(),
        )
        self.message_user(request, f"Paused {updated} service(s).", messages.SUCCESS)

    @admin.action(description="Activate selected services")
    def activate_services(self, request, queryset):
        updated = queryset.exclude(visibility=Service.Visibility.ACTIVE).update(
            visibility=Service.Visibility.ACTIVE,
            updated_at=timezone.now(),
        )
        self.message_user(request, f"Activated {updated} service(s).", messages.SUCCESS)


@admin.register(ServiceImage)
class ServiceImageAdmin(admin.ModelAdmin):
    list_display = ("id", "service", "service_owner", "image", "created_at")
    search_fields = ("service__title", "service__owner__username", "image")
    list_filter = ("created_at",)
    readonly_fields = ("created_at",)

    @admin.display(description="Service provider", ordering="service__owner__username")
    def service_owner(self, obj):
        return obj.service.owner


@admin.register(ProviderContact)
class ProviderContactAdmin(admin.ModelAdmin):
    list_display = ("user", "phone", "phone_normalized")
    search_fields = ("user__username", "user__email", "phone", "phone_normalized")
    readonly_fields = ("phone_normalized",)
