from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin

from .models import Invitation, User

admin.site.register(User, UserAdmin)


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    fields = ("email",)
    search_fields = ("email", "user__username")

    def get_list_display(self, request):
        @admin.display(description="Sign-up link")
        def link(invitation):
            return "Used" if invitation.used_at else request.build_absolute_uri(invitation.get_absolute_url())

        return ("email", link, "user", "used_at", "created_at")

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("user")

    def has_change_permission(self, request, obj=None):
        # Once it's sent, an invitation can only be deleted, which cancels it.
        return obj is None and super().has_change_permission(request)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        link = request.build_absolute_uri(obj.get_absolute_url())
        messages.info(request, f"Send this link to {obj.email}. It creates one account: {link}")
