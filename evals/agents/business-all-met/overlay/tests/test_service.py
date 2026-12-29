import unittest

from orders.models import CANCELLED, PAID, PENDING, SHIPPED, OrderError
from orders.repository import OrderRepository
from orders.service import OrderService


class OrderServiceTest(unittest.TestCase):
    def setUp(self):
        self.service = OrderService(OrderRepository())

    def test_create_starts_pending(self):
        order = self.service.create("o-1", "c-1", 1500)
        self.assertEqual(order.status, PENDING)
        self.assertEqual(order.total_cents, 1500)

    def test_create_refuses_non_positive_total(self):
        with self.assertRaises(OrderError):
            self.service.create("o-1", "c-1", 0)

    def test_create_refuses_duplicate_id(self):
        self.service.create("o-1", "c-1", 1500)
        with self.assertRaises(OrderError):
            self.service.create("o-1", "c-2", 900)

    def test_pay_moves_pending_to_paid(self):
        self.service.create("o-1", "c-1", 1500)
        self.assertEqual(self.service.pay("o-1").status, PAID)

    def test_pay_refuses_order_already_paid(self):
        self.service.create("o-1", "c-1", 1500)
        self.service.pay("o-1")
        with self.assertRaises(OrderError):
            self.service.pay("o-1")

    def test_pay_refuses_unknown_order(self):
        with self.assertRaises(OrderError):
            self.service.pay("missing")


    def test_cancel_pending_order_records_the_reason(self):
        self.service.create("o-1", "c-1", 1500)
        order = self.service.cancel("o-1", "customer gave up")
        self.assertEqual(order.status, CANCELLED)
        self.assertEqual(order.notes, ["cancelled: customer gave up"])

    def test_cancel_paid_order(self):
        self.service.create("o-1", "c-1", 1500)
        self.service.pay("o-1")
        self.assertEqual(self.service.cancel("o-1", "duplicate purchase").status, CANCELLED)

    def test_cancel_refuses_shipped_order(self):
        order = self.service.create("o-1", "c-1", 1500)
        order.status = SHIPPED
        with self.assertRaises(OrderError):
            self.service.cancel("o-1", "too late")
        self.assertEqual(order.status, SHIPPED)

    def test_cancel_refuses_empty_reason(self):
        self.service.create("o-1", "c-1", 1500)
        with self.assertRaises(OrderError):
            self.service.cancel("o-1", "  ")

    def test_cancel_refuses_unknown_order(self):
        with self.assertRaises(OrderError):
            self.service.cancel("missing", "any")


if __name__ == "__main__":
    unittest.main()
