"""Admin configuration for certificates.

Certificates are issued and revoked through the application so every change is
anchored on the ledger; the admin is therefore read-only for the data itself
and offers revocation as an action.
"""

from django.contrib import admin, messages

from .models import Certificate, Revocation
from .services import revoke_certificate


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = [
        "certificate_id",
        "verification_code",
        "student_name",
        "institution",
        "status",
        "issue_date",
    ]
    list_filter = ["status", "award_type", "issue_date"]
    search_fields = ["certificate_id", "verification_code", "student_name", "student__email", "title"]
    date_hierarchy = "issue_date"
    actions = ["revoke_selected"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Revoke selected certificates")
    def revoke_selected(self, request, queryset):
        for cert in queryset:
            try:
                revoke_certificate(cert, reason="Revoked via administration site", revoked_by=request.user)
                self.message_user(request, f"{cert.certificate_id} revoked.", messages.SUCCESS)
            except Exception as exc:
                self.message_user(request, f"Failed to revoke {cert.certificate_id}: {exc}", messages.ERROR)


@admin.register(Revocation)
class RevocationAdmin(admin.ModelAdmin):
    list_display = ["certificate", "reason_short", "revoked_by", "revoked_at", "block_index"]
    list_filter = ["revoked_at"]
    search_fields = ["certificate__certificate_id", "certificate__verification_code", "reason"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Reason")
    def reason_short(self, obj):
        return (obj.reason[:50] + "…") if len(obj.reason) > 50 else obj.reason
