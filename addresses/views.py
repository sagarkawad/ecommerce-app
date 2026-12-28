from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Address
from .serializers import AddressSerializer


def _make_default(address):
    """Make `address` the user's only default. Call inside a transaction."""
    Address.objects.filter(user=address.user, is_default=True).exclude(
        pk=address.pk
    ).update(is_default=False)
    if not address.is_default:
        address.is_default = True
        address.save(update_fields=["is_default", "updated_at"])


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def address_list(request):
    if request.method == "GET":
        addresses = Address.objects.filter(user=request.user).order_by(
            "-is_default", "-created_at"
        )
        return Response(AddressSerializer(addresses, many=True).data)

    serializer = AddressSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    with transaction.atomic():
        has_addresses = Address.objects.filter(user=request.user).exists()
        make_default = serializer.validated_data.get("is_default", False) or not has_addresses
        address = serializer.save(user=request.user, is_default=False)
        if make_default:
            _make_default(address)

    return Response(AddressSerializer(address).data, status=status.HTTP_201_CREATED)


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def address_detail(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)

    if request.method == "GET":
        return Response(AddressSerializer(address).data)

    if request.method == "DELETE":
        with transaction.atomic():
            was_default = address.is_default
            address.delete()
            if was_default:
                next_address = (
                    Address.objects.filter(user=request.user)
                    .order_by("-created_at")
                    .first()
                )
                if next_address:
                    _make_default(next_address)
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = AddressSerializer(address, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)

    # Reject before writing anything, so a 400 never leaves a partial update behind.
    wants_default = serializer.validated_data.pop("is_default", None)
    if wants_default is False and address.is_default:
        return Response(
            {"is_default": "Set another address as default instead."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():
        address = serializer.save()
        if wants_default is True:
            _make_default(address)

    return Response(AddressSerializer(address).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def set_default(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    with transaction.atomic():
        _make_default(address)
    address.refresh_from_db()
    return Response(AddressSerializer(address).data)
