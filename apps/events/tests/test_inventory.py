from django.core.exceptions import ValidationError

from apps.common.testing import BookingTestCase, create_show, create_ticket_type
from apps.events.inventory import (
    remaining_after_resize,
    validate_event_capacity,
    validate_ticket_type,
    validate_venue_capacity,
)
from apps.orders.services.payment_service import PaymentService


class InventoryTests(BookingTestCase):
    def test_new_ticket_type_starts_with_all_tickets_available(self):
        self.assertEqual(remaining_after_resize(None, 20), 20)

    def test_resizing_preserves_holds(self):
        self.book(3)
        self.regular.refresh_from_db()
        self.assertEqual(remaining_after_resize(self.regular, 12), 9)
        self.assertEqual(remaining_after_resize(self.regular, 3), 0)

    def test_cannot_reduce_below_sold_quantity(self):
        PaymentService.pay_order(self.book(3), self.customer, 'banking')
        self.regular.refresh_from_db()
        with self.assertRaises(ValidationError):
            remaining_after_resize(self.regular, 2)

    def test_reject_event_above_capacity(self):
        with self.assertRaises(ValidationError):
            validate_event_capacity(self.event.venue, 21)

    def test_new_type_cannot_exceed_combined_capacity(self):
        validate_ticket_type(self.event, None, 5)
        with self.assertRaises(ValidationError):
            validate_ticket_type(self.event, None, 6)

    def test_replacing_quantity_counts_the_type_only_once(self):
        validate_ticket_type(self.event, self.regular, 15)
        with self.assertRaises(ValidationError):
            validate_ticket_type(self.event, self.regular, 16)

    def test_venue_limit_is_applied_per_event(self):
        second = create_show(self.organizer)
        second.venue = self.event.venue
        second.save()
        create_ticket_type(second, 'Phổ thông', 100_000, 18)
        validate_venue_capacity(self.event.venue, 18)
        with self.assertRaises(ValidationError):
            validate_venue_capacity(self.event.venue, 17)

    def test_ticket_type_with_orders_cannot_move_between_shows(self):
        target = create_show(self.organizer)
        order = self.book()
        with self.assertRaises(ValidationError):
            validate_ticket_type(target, self.regular, 10)
        PaymentService.pay_order(order, self.customer, 'banking')
        with self.assertRaises(ValidationError):
            validate_ticket_type(target, self.regular, 10)

    def test_unsold_type_can_move_if_the_new_venue_has_room(self):
        target = create_show(self.organizer)
        validate_ticket_type(target, self.regular, 10)
        create_ticket_type(target, 'VIP', 250_000, 11)
        with self.assertRaises(ValidationError):
            validate_ticket_type(target, self.regular, 10)
