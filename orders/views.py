from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Order
from .serializers import CheckoutSerializer, OrderSerializer
from .services import CheckoutError, create_order_from_cart


def _user_orders(user):
    return Order.objects.filter(user=user).prefetch_related("items")


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def order_list(request):
    if request.method == "GET":
        return Response(OrderSerializer(_user_orders(request.user), many=True).data)

    serializer = CheckoutSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        order = create_order_from_cart(
            request.user, serializer.validated_data.get("address_id")
        )
    except CheckoutError as e:
        body = {"detail": e.message}
        if e.errors:
            body["errors"] = e.errors
        return Response(body, status=e.status)

    return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def order_detail(request, pk):
    order = get_object_or_404(_user_orders(request.user), pk=pk)
    return Response(OrderSerializer(order).data)
