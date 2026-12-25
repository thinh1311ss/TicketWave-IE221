from django.contrib import admin

from .models import Coupon, Order, OrderItem
from .services.order_service import OrderService


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('ticket_type', 'quantity', 'unit_price', 'line_total')
    can_delete = False

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('ticket_type__event')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ('code', 'discount_percent', 'valid_from', 'valid_to', 'max_uses', 'used_count', 'is_active')
    list_filter = ('is_active', 'valid_from', 'valid_to')
    search_fields = ('code',)
    ordering = ('-valid_from', '-id')
    readonly_fields = ('used_count',)

    def save_model(self, request, obj, form, change):
        if obj.code:
            obj.code = obj.code.strip().upper()
        super().save_model(request, obj, form, change)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_code', 'user', 'total_amount', 'status',
                    'expires_at', 'created_at')
    list_filter = ('status', 'payment_method')
    search_fields = ('order_code', 'user__username')
    inlines = [OrderItemInline]
    actions = ['cancel_pending_orders']

    # Direct edits bypass stock and coupon updates.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_cancel_permission(self, request):
        return request.user.has_perm('orders.change_order')

    @admin.action(description='Cancel pending orders and release tickets', permissions=['cancel'])
    def cancel_pending_orders(self, request, queryset):
        """Cancel selected orders through the order service."""
        total_selected = queryset.count()
        pending_ids = list(queryset.filter(status=Order.Status.PENDING).values_list('pk', flat=True))
        cancelled = 0
        expired = 0
        for order_id in pending_ids:
            if OrderService.cancel_pending(order_id):
                cancelled += 1
            elif Order.objects.filter(pk=order_id, status=Order.Status.EXPIRED).exists():
                expired += 1
        skipped = total_selected - cancelled - expired
        self.message_user(
            request,
            f'Cancelled {cancelled} pending order(s); {expired} expired; {skipped} skipped.',
        )
