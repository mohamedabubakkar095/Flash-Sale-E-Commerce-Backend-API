from decimal import Decimal
from django.core.cache import cache
from django.db import transaction
from rest_framework import views, generics, status, permissions
from rest_framework.response import Response
from .models import Cart, CartItem, Order, OrderItem
from products.models import Product
from products.views import PRODUCT_LIST_CACHE_KEY
from .serializers import CartItemSerializer, AddToCartSerializer, OrderSerializer
from .tasks import send_order_confirmation_email


class CartView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        cart, _ = Cart.objects.get_or_create(user=request.user)
        items = cart.items.select_related("product").all()
        serializer = CartItemSerializer(items, many=True)
        total = sum(item["subtotal"] for item in serializer.data)
        return Response({"items": serializer.data, "total_amount": total})

    def post(self, request):
        serializer = AddToCartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        product = serializer.validated_data["product"]
        quantity = serializer.validated_data["quantity"]
        cart, _ = Cart.objects.get_or_create(user=request.user)

        cart_item, created = CartItem.objects.get_or_create(
            cart=cart, product=product, defaults={"quantity": quantity}
        )
        if not created:
            new_qty = cart_item.quantity + quantity
            if new_qty > product.stock:
                return Response(
                    {"error": f"Cannot exceed available stock ({product.stock})."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            cart_item.quantity = new_qty
            cart_item.save()

        return Response({"message": "Item added to cart"}, status=status.HTTP_200_OK)


class CheckoutView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        lock_key = f"checkout_lock:user:{request.user.id}"
        with cache.lock(lock_key, timeout=10, blocking_timeout=3):
            return self._process_checkout(request)

    @transaction.atomic
    def _process_checkout(self, request):
        cart = Cart.objects.filter(user=request.user).first()
        if not cart or not cart.items.exists():
            return Response({"error": "Your cart is empty."}, status=status.HTTP_400_BAD_REQUEST)

        cart_items = list(cart.items.select_related("product"))
        product_ids = [item.product.id for item in cart_items]

        locked_products = {
            p.id: p for p in Product.objects.select_for_update().filter(id__in=product_ids)
        }

        total_amount = Decimal("0.00")
        order_items_to_create = []

        for item in cart_items:
            product = locked_products[item.product.id]
            if item.quantity > product.stock:
                return Response(
                    {"error": f"Insufficient stock for {product.name}. Available: {product.stock}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            price = (
                product.flash_sale_price
                if (product.is_flash_sale and product.flash_sale_price)
                else product.price
            )
            total_amount += price * item.quantity

            product.stock -= item.quantity
            product.save(update_fields=["stock"])

            order_items_to_create.append(
                OrderItem(product=product, quantity=item.quantity, price_at_purchase=price)
            )

        order = Order.objects.create(user=request.user, total_amount=total_amount, status=Order.Status.PAID)
        for oi in order_items_to_create:
            oi.order = order
        OrderItem.objects.bulk_create(order_items_to_create)

        cart.items.all().delete()

        # Database commit aanadhum cache clear panni background email task trigger panrom
        order_id = str(order.id)

        def on_checkout_commit():
            cache.delete(PRODUCT_LIST_CACHE_KEY)
            send_order_confirmation_email.delay(order_id)

        transaction.on_commit(on_checkout_commit)

        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


class OrderHistoryView(generics.ListAPIView):
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related("items__product").order_by("-created_at")