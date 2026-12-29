from django.db.models import Sum
from .models import OrderItem
def site_context(request):
    count=0
    if request.user.is_authenticated and not request.user.operator:
        count=OrderItem.objects.filter(order__customer=request.user,order__order_status='DRAFT').aggregate(n=Sum('quantity'))['n'] or 0
    return {'cart_count':count}
