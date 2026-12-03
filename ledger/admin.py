"""Admin configuration for the blockchain ledger (strictly read-only)."""

from django.contrib import admin

from .models import Block


@admin.register(Block)
class BlockAdmin(admin.ModelAdmin):
    list_display = ["index", "short_hash", "data_type", "timestamp", "transaction_count"]
    list_filter = ["data_type"]
    search_fields = ["hash", "previous_hash"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields] + ["transaction_count"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
