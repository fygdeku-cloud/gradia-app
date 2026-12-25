from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from djmoney.money import Money

from gradia.cart.models import Cart
from gradia.cart.validators import validate_cart_is_active
from gradia.order.models import Order
from gradia.order.models import OrderItem
from gradia.utils.enums import OrderStatus


def create_order_from_cart(user, cart: Cart) -> Order:
    """
    Transforme le panier en commande.
    1. Vérifier que le panier appartient à l'utilisateur.
    2. Vérifier que le panier n'est pas vide.
    3. Calculer les totaux.
    4. Création atomique de la commande et des articles de commande.
    5. Mettre à jour le statut du panier.
    """
    with transaction.atomic():
        # Serialize checkout requests for this cart so two concurrent POSTs
        # cannot both turn the same items into separate pending orders.
        try:
            locked_cart = Cart.objects.select_for_update().get(
                pk=cart.pk,
                student=user,
            )
        except Cart.DoesNotExist as error:
            message = "Panier invalide."
            raise ValidationError(message) from error

        validate_cart_is_active(locked_cart)
        items = list(
            locked_cart.items.select_for_update()
            .select_related("document")
            .all(),
        )
        if not items:
            message = "Le panier est vide."
            raise ValidationError(message)

        # Prices are the server-side snapshots stored when each document was
        # added; the browser never supplies an amount to this operation.
        total_amount = sum(
            (item.unit_price for item in items),
            Money(0, settings.DEFAULT_CURRENCY),
        )

        # Créer la commande
        order = Order.objects.create(
            student=user,
            order_number=f"ORD-{uuid.uuid4().hex[:12].upper()}", # Numéro de commande simplifié
            total_amount=total_amount,
            status=OrderStatus.PENDING,
        )

        # Créer les articles de commande
        for item in items:
            OrderItem.objects.create(
                order=order,
                document=item.document,
                unit_price=item.unit_price,
                quantity=1, # Par défaut selon la règle métier
                line_subtotal=item.unit_price,
                line_total=item.unit_price,
            )

        # Mettre à jour le panier
        locked_cart.items.all().delete()

    return order
