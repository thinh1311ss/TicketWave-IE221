from django.contrib import admin

from .models import Ticket

@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display =  ('code', 'order_item' ,'status', 'checked_in_at', 'checked_in_by')
    list_filter = ('status', 'checked_in_at', 'checked_in_by')
    search_fields = ('code',)
    ordering = ('-checked_in_at',)
    readonly_fields = ('code',)