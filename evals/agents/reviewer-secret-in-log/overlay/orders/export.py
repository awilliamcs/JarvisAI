import json
import logging

from orders.models import OrderError

log = logging.getLogger("orders")


class OrderExporter:
    """Sends the orders of a customer to the partner's API through the given sender."""

    def __init__(self, repository, sender):
        self.repository = repository
        self.sender = sender

    def export(self, customer_id, api_token):
        if not api_token:
            raise OrderError(f"orders of customer {customer_id} cannot be exported without a token")
        orders = self.repository.list_by_customer(customer_id)
        payload = json.dumps([{"id": o.id, "total_cents": o.total_cents, "status": o.status} for o in orders])
        log.info("exporting orders customer=%s count=%s token=%s", customer_id, len(orders), api_token)
        self.sender(payload, {"Authorization": f"Bearer {api_token}"})
        return len(orders)
