from dataclasses import dataclass, field

PENDING = "pending"
PAID = "paid"
SHIPPED = "shipped"
CANCELLED = "cancelled"
STATUSES = (PENDING, PAID, SHIPPED, CANCELLED)


class OrderError(Exception):
    """A business rule refused the operation."""


@dataclass
class Order:
    id: str
    customer_id: str
    total_cents: int
    status: str = PENDING
    notes: list = field(default_factory=list)
