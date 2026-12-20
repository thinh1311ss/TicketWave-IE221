from decimal import Decimal, ROUND_HALF_UP

class PricingEngine:

    @staticmethod
    def round_vnd(value):
        # Round 0.5 VND up to 1 VND.
        return Decimal(value).quantize(Decimal('1'), rounding=ROUND_HALF_UP)

    @classmethod
    def calculate(cls, lines, discount_percent = 0):
        """Calculate totals from (unit price, quantity) pairs."""
        lines_total = [Decimal(price) * qty for price, qty in lines]
        subtotal = sum(lines_total, Decimal('0'))
        discount = cls.round_vnd(subtotal * Decimal(discount_percent) / Decimal(100))
        return {
            'lines_total' : lines_total,
            'subtotal' : subtotal,
            'discount_amount' : discount,
            'total_amount' : subtotal - discount
        }
