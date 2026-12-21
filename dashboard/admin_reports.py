from django.contrib import admin, messages
from django.utils import timezone

from .models import Service, ServiceReport


@admin.register(ServiceReport)
class ServiceReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "service_title",
        "reporter",
        "reason",
        "status",
        "created_at",
        "reviewed_by",
    )
    list_filter = ("status", "reason", "created_at")
    search_fields = (
        "service_title",
        "service__title",
        "service__owner__username",
        "reporter__username",
        "details",
        "admin_notes",
    )
    readonly_fields = (
        "service",
        "service_title",
        "reporter",
        "reason",
        "details",
        "reviewed_by",
        "reviewed_at",
        "created_at",
        "updated_at",
    )
    fields = (
        "service",
        "service_title",
        "reporter",
        "reason",
        "details",
        "status",
        "admin_notes",
        "reviewed_by",
        "reviewed_at",
        "created_at",
        "updated_at",
    )
    date_hierarchy = "created_at"
    actions = (
        "mark_reports_reviewed",
        "dismiss_reports",
        "pause_reported_services",
    )

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if obj.status == ServiceReport.Status.PENDING:
            obj.reviewed_by = None
            obj.reviewed_at = None
        else:
            obj.reviewed_by = request.user
            obj.reviewed_at = timezone.now()
        super().save_model(request, obj, form, change)

    @staticmethod
    def record_review(queryset, *, status, reviewer, reviewed_at):
        return queryset.update(
            status=status,
            reviewed_by=reviewer,
            reviewed_at=reviewed_at,
            updated_at=reviewed_at,
        )

    @admin.action(description="Mark selected reports as reviewed")
    def mark_reports_reviewed(self, request, queryset):
        now = timezone.now()
        updated = self.record_review(
            queryset,
            status=ServiceReport.Status.REVIEWED,
            reviewer=request.user,
            reviewed_at=now,
        )
        self.message_user(request, f"Marked {updated} report(s) reviewed.", messages.SUCCESS)

    @admin.action(description="Dismiss selected reports")
    def dismiss_reports(self, request, queryset):
        now = timezone.now()
        updated = self.record_review(
            queryset,
            status=ServiceReport.Status.DISMISSED,
            reviewer=request.user,
            reviewed_at=now,
        )
        self.message_user(request, f"Dismissed {updated} report(s).", messages.SUCCESS)

    @admin.action(description="Pause services from selected reports")
    def pause_reported_services(self, request, queryset):
        now = timezone.now()
        service_ids = set(
            queryset.exclude(service__isnull=True).values_list("service_id", flat=True)
        )
        paused_count = Service.objects.filter(pk__in=service_ids).exclude(
            visibility=Service.Visibility.PAUSED
        ).update(
            visibility=Service.Visibility.PAUSED,
            updated_at=now,
        )
        report_count = self.record_review(
            queryset,
            status=ServiceReport.Status.ACTION_TAKEN,
            reviewer=request.user,
            reviewed_at=now,
        )
        self.message_user(
            request,
            f"Paused {paused_count} service(s) and updated {report_count} report(s).",
            messages.SUCCESS,
        )
