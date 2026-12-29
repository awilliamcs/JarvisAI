class OrderRepository:
    """In-memory repository. `find` returns None for an unknown id; `list_by_customer` returns [] when there is none."""

    def __init__(self):
        self._orders = {}

    def save(self, order):
        self._orders[order.id] = order
        return order

    def find(self, order_id):
        return self._orders.get(order_id)

    def list_by_customer(self, customer_id):
        return [o for o in self._orders.values() if o.customer_id == customer_id]
