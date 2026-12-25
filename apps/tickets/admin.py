from django.contrib import admin

from .models import Ticket

@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ('code', 'order_item', 'status', 'checked_in_at', 'checked_in_by')
    list_select_related = ('order_item__order', 'order_item__ticket_type', 'checked_in_by')
    list_filter = ('status', 'checked_in_at', 'checked_in_by')
    search_fields = ('code',)
    ordering = ('-checked_in_at',)
    readonly_fields = ('code', 'order_item', 'status', 'checked_in_at', 'checked_in_by')

    # Direct edits bypass payment and check-in rules.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
