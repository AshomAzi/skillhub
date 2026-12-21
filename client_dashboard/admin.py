from django.contrib import admin, messages

from .models import SavedService, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "photo")
    search_fields = ("user__username", "user__email")
    actions = ("clear_profile_photos",)

    @admin.action(description="Remove selected profile photos")
    def clear_profile_photos(self, request, queryset):
        cleared = 0
        for profile in queryset.exclude(photo=""):
            profile.photo.delete(save=False)
            profile.photo = ""
            profile.save(update_fields=("photo",))
            cleared += 1
        self.message_user(
            request,
            f"Removed {cleared} profile photo(s).",
            messages.SUCCESS,
        )


@admin.register(SavedService)
class SavedServiceAdmin(admin.ModelAdmin):
    list_display = ("user", "service", "created_at")
    list_filter = ("created_at",)
    search_fields = ("user__username", "user__email", "service__title")
    readonly_fields = ("created_at",)
