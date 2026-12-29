import logging

from orders.models import CANCELLED, PAID, PENDING, Order, OrderError

log = logging.getLogger("orders")


class OrderService:
    def __init__(self, repository):
        self.repository = repository

    def create(self, order_id, customer_id, total_cents):
        if total_cents <= 0:
            raise OrderError("the total of an order must be positive")
        if self.repository.find(order_id) is not None:
            raise OrderError(f"order {order_id} already exists")
        order = self.repository.save(Order(order_id, customer_id, total_cents))
        log.info("order created id=%s customer=%s", order.id, order.customer_id)
        return order

    def pay(self, order_id):
        order = self._get(order_id)
        if order.status != PENDING:
            raise OrderError(f"order {order_id} cannot be paid: status {order.status}")
        order.status = PAID
        self.repository.save(order)
        log.info("order paid id=%s", order.id)
        return order

    def cancel(self, order_id, reason):
        if not reason or not reason.strip():
            raise OrderError(f"order {order_id} cannot be cancelled without a reason")
        order = self._get(order_id)
        if order.status not in (PENDING, PAID):
            raise OrderError(f"order {order_id} cannot be cancelled: status {order.status}")
        order.status = CANCELLED
        order.notes.append(f"cancelled: {reason.strip()}")
        self.repository.save(order)
        log.info("order cancelled id=%s", order.id)
        return order

    def _get(self, order_id):
        order = self.repository.find(order_id)
        if order is None:
            raise OrderError(f"order {order_id} not found")
        return order
