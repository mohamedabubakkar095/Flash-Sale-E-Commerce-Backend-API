from rest_framework import serializers
from .models import Cart, CartItem, Order, OrderItem
from products.models import Product

class CartItemSerializer(serializers.ModelSerializer):
    product_name = serializers.ReadOnlyField(source="product.name")
    unit_price = serializers.SerializerMethodField()
    subtotal = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = ("id", "product", "product_name", "quantity", "unit_price", "subtotal")

    def get_unit_price(self, obj):
        if obj.product.is_flash_sale and obj.product.flash_sale_price:
            return obj.product.flash_sale_price
        return obj.product.price

    def get_subtotal(self, obj):
        return self.get_unit_price(obj) * obj.quantity

class AddToCartSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)

    def validate(self, data):
        try:
            product = Product.objects.get(id=data["product_id"])
        except Product.DoesNotExist:
            raise serializers.ValidationError("Product not found.")
        
        if data["quantity"] > product.stock:
            raise serializers.ValidationError(f"Only {product.stock} items available in stock.")
        
        data["product"] = product
        return data

class OrderItemSerializer(serializers.ModelSerializer):
    product_name = serializers.ReadOnlyField(source="product.name")

    class Meta:
        model = OrderItem
        fields = ("product", "product_name", "quantity", "price_at_purchase")

class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = ("id", "status", "total_amount", "created_at", "items")