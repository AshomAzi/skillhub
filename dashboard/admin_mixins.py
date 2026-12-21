from django.contrib import admin


class ExistingRecordsOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False
