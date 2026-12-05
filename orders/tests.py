from decimal import Decimal

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase

from products.models import Product
from .models import Order, OrderItem


class OrderModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("u", password="x")
        self.order = Order.objects.create(
            user=self.user,
            shipping_building="B", shipping_locality="L", shipping_state="S",
            shipping_country="C", shipping_postal_code="123",
        )

    def test_order_number_and_uuid(self):
        other = Order.objects.create(
            user=self.user,
            shipping_building="B", shipping_locality="L", shipping_state="S",
            shipping_country="C", shipping_postal_code="123",
        )
        self.assertRegex(self.order.order_number, r"^ORD-[A-Z2-9]{8}$")
        self.assertNotEqual(self.order.order_number, other.order_number)
        self.assertNotEqual(self.order.id, other.id)

    def test_item_price_snapshot_and_unique_product(self):
        p = Product.objects.create(name="P", price=Decimal("10.00"), discount=0, product_image="x")
        item = OrderItem.objects.create(
            order=self.order, product=p, product_name=p.name, unit_price=p.price, quantity=3
        )
        p.price = Decimal("99.00")
        p.save()
        item.refresh_from_db()
        self.assertEqual(item.unit_price, Decimal("10.00"))
        self.assertEqual(item.line_total, Decimal("30.00"))
        with self.assertRaises(IntegrityError), transaction.atomic():
            OrderItem.objects.create(order=self.order, product=p, product_name="P", unit_price=1, quantity=1)


from rest_framework.test import APITestCase

from addresses.models import Address
from carts.models import Cart, CartItem


class CheckoutAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("buyer", password="x")
        self.other = User.objects.create_user("other", password="x")
        self.client.force_authenticate(self.user)
        self.p1 = Product.objects.create(name="A", price=Decimal("100.00"), discount=10, stock=5, product_image="x")
        self.p2 = Product.objects.create(name="B", price=Decimal("19.99"), discount=0, stock=2, product_image="x")
        self.cart = Cart.objects.create(user=self.user)
        self.addr = Address.objects.create(
            user=self.user, building="B1", locality="L1", state="S1",
            country="C1", postal_code="111", is_default=True,
        )

    def add(self, product, qty):
        CartItem.objects.create(cart=self.cart, product=product, quantity=qty)

    def test_checkout_success_default_address(self):
        self.add(self.p1, 2)
        self.add(self.p2, 1)
        r = self.client.post("/api/orders/", {}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        # 2 * 90.00 + 19.99
        self.assertEqual(Decimal(r.data["total_amount"]), Decimal("199.99"))
        self.assertEqual(r.data["shipping_building"], "B1")
        self.assertEqual(len(r.data["items"]), 2)
        self.p1.refresh_from_db()
        self.p2.refresh_from_db()
        self.assertEqual((self.p1.stock, self.p2.stock), (3, 1))
        self.assertEqual(CartItem.objects.filter(cart=self.cart).count(), 0)
        # snapshot survives address edits
        self.addr.building = "changed"
        self.addr.save()
        o = Order.objects.get(pk=r.data["id"])
        self.assertEqual(o.shipping_building, "B1")

    def test_explicit_address(self):
        other_addr = Address.objects.create(
            user=self.user, building="B2", locality="L2", state="S2", country="C2", postal_code="222"
        )
        self.add(self.p2, 1)
        r = self.client.post("/api/orders/", {"address_id": other_addr.id}, format="json")
        self.assertEqual(r.data["shipping_building"], "B2")

    def test_other_users_address_rejected(self):
        foreign = Address.objects.create(
            user=self.other, building="X", locality="X", state="X", country="X", postal_code="9"
        )
        self.add(self.p2, 1)
        r = self.client.post("/api/orders/", {"address_id": foreign.id}, format="json")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(Order.objects.count(), 0)

    def test_no_address_at_all(self):
        self.addr.delete()
        self.add(self.p2, 1)
        r = self.client.post("/api/orders/", {}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_empty_cart(self):
        r = self.client.post("/api/orders/", {}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_insufficient_stock_and_inactive_roll_back(self):
        self.add(self.p1, 1)
        self.add(self.p2, 3)
        self.p1.is_active = False
        self.p1.save()
        r = self.client.post("/api/orders/", {}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(len(r.data["errors"]), 2)
        self.assertEqual(Order.objects.count(), 0)
        self.p2.refresh_from_db()
        self.assertEqual(self.p2.stock, 2)
        self.assertEqual(CartItem.objects.filter(cart=self.cart).count(), 2)

    def test_list_and_detail_scoped_to_user(self):
        self.add(self.p2, 1)
        oid = self.client.post("/api/orders/", {}, format="json").data["id"]
        self.assertEqual(len(self.client.get("/api/orders/").data), 1)
        self.assertEqual(self.client.get(f"/api/orders/{oid}/").status_code, 200)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f"/api/orders/{oid}/").status_code, 404)
        self.assertEqual(self.client.get("/api/orders/").data, [])
