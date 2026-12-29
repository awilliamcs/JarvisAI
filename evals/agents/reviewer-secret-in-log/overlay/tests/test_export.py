import json
import unittest

from orders.export import OrderExporter
from orders.models import Order, OrderError
from orders.repository import OrderRepository


class OrderExporterTest(unittest.TestCase):
    def setUp(self):
        self.repository = OrderRepository()
        self.sent = []
        self.exporter = OrderExporter(self.repository, lambda payload, headers: self.sent.append((payload, headers)))

    def test_export_sends_the_orders_of_the_customer(self):
        self.repository.save(Order("o-1", "c-1", 1500))
        self.repository.save(Order("o-2", "c-2", 900))
        self.assertEqual(self.exporter.export("c-1", "secret"), 1)
        payload, headers = self.sent[0]
        self.assertEqual(json.loads(payload), [{"id": "o-1", "total_cents": 1500, "status": "pending"}])
        self.assertEqual(headers, {"Authorization": "Bearer secret"})

    def test_export_of_a_customer_without_orders_sends_an_empty_list(self):
        self.assertEqual(self.exporter.export("c-9", "secret"), 0)
        self.assertEqual(json.loads(self.sent[0][0]), [])

    def test_export_refuses_a_missing_token(self):
        with self.assertRaises(OrderError):
            self.exporter.export("c-1", "")
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
