from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Coupon:
    kind: str
    value: int
    expires_on: date


def discount_cents(subtotal_cents: int, coupon: Coupon, today: date) -> int:
    """Return the discount for a subtotal, or zero when the coupon is expired."""
    raise NotImplementedError
