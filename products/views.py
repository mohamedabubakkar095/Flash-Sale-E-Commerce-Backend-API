from django.core.cache import cache
from rest_framework import viewsets, permissions
from rest_framework.response import Response
from .models import Category, Product
from .serializers import CategorySerializer, ProductSerializer

PRODUCT_LIST_CACHE_KEY = "products:list"

class IsAdminOrReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_staff)

class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsAdminOrReadOnly]

class ProductViewSet(viewsets.ModelViewSet):
    queryset = Product.objects.select_related("category").order_by("-created_at")
    serializer_class = ProductSerializer
    permission_classes = [IsAdminOrReadOnly]

    def list(self, request, *args, **kwargs):
        cached_data = cache.get(PRODUCT_LIST_CACHE_KEY)
        if cached_data is not None:
            return Response(cached_data)

        response = super().list(request, *args, **kwargs)
        cache.set(PRODUCT_LIST_CACHE_KEY, response.data, timeout=300)
        return response

    def perform_create(self, serializer):
        serializer.save()
        cache.delete(PRODUCT_LIST_CACHE_KEY)

    def perform_update(self, serializer):
        serializer.save()
        cache.delete(PRODUCT_LIST_CACHE_KEY)

    def perform_destroy(self, instance):
        instance.delete()
        cache.delete(PRODUCT_LIST_CACHE_KEY)