from datetime import timedelta
from celery import shared_task
from django.core.mail import send_mail
from django.utils import timezone
from .models import Order, CartItem

@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_order_confirmation_email(self, order_id):
    order = Order.objects.select_related("user").get(id=order_id)
    subject = f"Order Confirmed! #{str(order.id)[:8]}"
    message = (
        f"Hi {order.user.username},\n\n"
        f"Your flash sale order for ₹{order.total_amount} has been confirmed!\n"
        f"Status: {order.status}\n\n"
        f"Thank you for shopping with us."
    )
    send_mail(subject, message, "noreply@flashsale.in", [order.user.email])
    return f"Email sent to {order.user.email}"

@shared_task
def cleanup_abandoned_carts():
    # 15 mins-ku mela update aagama irukkura cart items-ah clear panrom
    expiry_time = timezone.now() - timedelta(minutes=15)
    deleted_count, _ = CartItem.objects.filter(cart__updated_at__lt=expiry_time).delete()
    return f"Cleaned {deleted_count} abandoned cart items"