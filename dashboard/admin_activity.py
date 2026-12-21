from django.contrib import admin

from .admin_mixins import ExistingRecordsOnlyAdmin
from .models import Booking, ChatMessage, Notification, Review


@admin.register(Booking)
class BookingAdmin(ExistingRecordsOnlyAdmin):
    list_display = ("id", "service", "buyer", "status", "quoted_amount", "created_at")
    list_filter = ("status", "created_at", "delivered_at")
    search_fields = (
        "service__title",
        "service__owner__username",
        "buyer__username",
        "brief",
        "delivery_note",
    )
    readonly_fields = (
        "service",
        "buyer",
        "brief",
        "preferred_date",
        "quoted_amount",
        "delivery_file",
        "delivery_link",
        "delivery_note",
        "delivered_at",
        "created_at",
        "updated_at",
    )
    fields = readonly_fields[:5] + ("status",) + readonly_fields[5:]
    date_hierarchy = "created_at"
    list_per_page = 50

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ChatMessage)
class ChatMessageAdmin(ExistingRecordsOnlyAdmin):
    list_display = ("booking", "sender", "created_at", "text_preview")
    list_filter = ("created_at",)
    search_fields = ("booking__id", "sender__username", "text")
    readonly_fields = ("booking", "sender", "text", "created_at")
    date_hierarchy = "created_at"

    @admin.display(description="Message")
    def text_preview(self, obj):
        return obj.text[:100]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Review)
class ReviewAdmin(ExistingRecordsOnlyAdmin):
    list_display = ("booking", "provider", "buyer", "rating", "created_at", "comment_preview")
    list_filter = ("rating", "created_at")
    search_fields = (
        "booking__service__title",
        "booking__service__owner__username",
        "booking__buyer__username",
        "comment",
    )
    readonly_fields = ("booking", "rating", "comment", "created_at")
    date_hierarchy = "created_at"

    @admin.display(description="Provider", ordering="booking__service__owner__username")
    def provider(self, obj):
        return obj.booking.service.owner

    @admin.display(description="Client", ordering="booking__buyer__username")
    def buyer(self, obj):
        return obj.booking.buyer

    @admin.display(description="Review")
    def comment_preview(self, obj):
        return obj.comment[:100]


@admin.register(Notification)
class NotificationAdmin(ExistingRecordsOnlyAdmin):
    list_display = ("recipient", "actor", "booking", "kind", "is_read", "created_at")
    list_filter = ("kind", "is_read", "created_at")
    search_fields = (
        "recipient__username",
        "actor__username",
        "booking__id",
        "message",
    )
    readonly_fields = (
        "recipient",
        "actor",
        "booking",
        "kind",
        "message",
        "is_read",
        "created_at",
    )
    date_hierarchy = "created_at"
