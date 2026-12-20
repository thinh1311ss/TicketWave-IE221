from apps.orders.services.order_service import OrderService


class RefreshHoldsMixin:
    """Release expired holds before listing or retrieving records."""

    def list(self, request, *args, **kwargs):
        OrderService.release_expired()
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        OrderService.release_expired()
        return super().retrieve(request, *args, **kwargs)
