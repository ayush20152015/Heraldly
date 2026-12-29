from django.contrib import admin

from .models import Call


@admin.register(Call)
class CallAdmin(admin.ModelAdmin):
    """A read-only log: adding a row here would not place a call."""

    list_display = ["created_at", "user", "phone_number", "status", "simulated", "provider"]
    list_filter = ["status", "simulated", "provider"]
    search_fields = ["phone_number", "provider_call_id"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
