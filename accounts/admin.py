from django.contrib import admin

from .models import LoginEvent, PhoneVerification


@admin.register(LoginEvent)
class LoginEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "identifier", "ip", "success", "path")
    list_filter = ("success",)
    search_fields = ("identifier", "ip")

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PhoneVerification)
class PhoneVerificationAdmin(admin.ModelAdmin):
    """Read-only log of the SMS codes (only a hash of each code is stored)."""
    list_display = ("created_at", "phone", "ip", "attempts", "verified_at", "used")
    list_filter = ("used",)
    search_fields = ("phone", "ip")

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
