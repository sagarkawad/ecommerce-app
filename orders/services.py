from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from addresses.models import Address
from carts.models import CartItem
from products.models import Product

from .models import Order, OrderItem

CENT = Decimal("0.01")


class CheckoutError(Exception):
    def __init__(self, message, errors=None, status=400):
        super().__init__(message)
        self.message = message
        self.errors = errors or []
        self.status = status


def discounted_price(price, discount_percent):
    """Price after a percentage discount, rounded to cents."""
    factor = (Decimal(100) - Decimal(discount_percent)) / Decimal(100)
    return (price * factor).quantize(CENT, rounding=ROUND_HALF_UP)


def _resolve_address(user, address_id):
    if address_id is not None:
        try:
            return Address.objects.get(pk=address_id, user=user)
        except Address.DoesNotExist:
            raise CheckoutError("Address not found.", status=404)
    address = Address.objects.filter(user=user, is_default=True).first()
    if address is None:
        raise CheckoutError("No address given and no default address is set.")
    return address


def create_order_from_cart(user, address_id=None):
    """Turn the user's cart into an order. All or nothing."""
    with transaction.atomic():
        cart_items = list(
            CartItem.objects.filter(cart__user=user).order_by("product_id")
        )
        if not cart_items:
            raise CheckoutError("Your cart is empty.")

        address = _resolve_address(user, address_id)

        # Lock product rows in a fixed order so concurrent checkouts can't
        # oversell stock or deadlock each other.
        products = {
            p.pk: p
            for p in Product.objects.select_for_update()
            .filter(pk__in=[ci.product_id for ci in cart_items])
            .order_by("pk")
        }

        errors = []
        for ci in cart_items:
            product = products[ci.product_id]
            if not product.is_active:
                errors.append(f"'{product.name}' is no longer available.")
            elif product.stock < ci.quantity:
                errors.append(
                    f"Not enough stock for '{product.name}': "
                    f"requested {ci.quantity}, available {product.stock}."
                )
        if errors:
            raise CheckoutError("Some items can't be ordered.", errors=errors)

        lines = []
        total = Decimal("0.00")
        for ci in cart_items:
            product = products[ci.product_id]
            unit_price = discounted_price(product.price, product.discount)
            total += unit_price * ci.quantity
            lines.append((product, ci.quantity, unit_price))

        order = Order.objects.create(
            user=user,
            total_amount=total,
            shipping_building=address.building,
            shipping_locality=address.locality,
            shipping_state=address.state,
            shipping_country=address.country,
            shipping_postal_code=address.postal_code,
        )
        OrderItem.objects.bulk_create(
            OrderItem(
                order=order,
                product=product,
                product_name=product.name,
                unit_price=unit_price,
                quantity=quantity,
            )
            for product, quantity, unit_price in lines
        )

        for product, quantity, _ in lines:
            product.stock -= quantity
            product.save(update_fields=["stock", "updated_at"])

        CartItem.objects.filter(pk__in=[ci.pk for ci in cart_items]).delete()

    return order
