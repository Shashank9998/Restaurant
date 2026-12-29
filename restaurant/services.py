from decimal import Decimal,ROUND_HALF_UP
from collections import defaultdict
from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import *
def money(n): return Decimal(n).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
def setting(key,default):
    val=SystemSetting.objects.filter(setting_key=key).values_list('setting_value',flat=True).first()
    try: return max(Decimal(0),Decimal(val)) if val is not None else Decimal(default)
    except Exception: return Decimal(default)
def cart_for(user): return Order.objects.get_or_create(customer=user,order_status='DRAFT')[0]
def totals(order,service='TAKEAWAY',offer=None):
    lines=list(order.items.select_related('menu_item__category'))
    subtotal=sum((x.quantity*x.menu_item.price for x in lines),Decimal(0))
    quantities={x.menu_item_id:x.quantity for x in lines}
    discount=Decimal(0)
    if offer:
        if not offer.is_active or not offer.starts_at<=timezone.now()<=offer.ends_at or subtotal<offer.min_order_amount: raise ValidationError('Coupon is expired or minimum amount not met.')
        if any(quantities.get(r.menu_item_id,0)<r.required_quantity for r in offer.requirements.all()): raise ValidationError('Cart does not meet combo requirements.')
        discount=min(subtotal,offer.discount_value if offer.discount_type=='FIXED' else subtotal*offer.discount_value/100)
    discount=money(discount)
    tax=money((subtotal-discount)*min(setting('tax_percent','5'),Decimal(100))/100)
    fee=money(setting('delivery_fee','40')) if service=='DELIVERY' else Decimal(0)
    return dict(subtotal=money(subtotal),discount_amount=discount,tax_amount=tax,delivery_fee=fee,total_amount=money(subtotal-discount+tax+fee))

def transition(order,new,actor,note=''):
    old=order.order_status
    order.order_status=new
    order.save(update_fields=['order_status','stock_consumed','cancelled_at','cancel_reason'])
    OrderStatusHistory.objects.create(order=order,changed_by=actor,previous_status=old,new_status=new,note=note)

def allowed_next(order):
    d={'CONFIRMED':'ACCEPTED','ACCEPTED':'PREPARING','PREPARING':'READY','READY':'OUT_FOR_DELIVERY' if order.service_type=='DELIVERY' else 'COMPLETED','OUT_FOR_DELIVERY':'COMPLETED'}
    return d.get(order.order_status)

@transaction.atomic
def advance(order,actor,new):
    order=Order.objects.select_for_update().get(pk=order.pk)
    if new!=allowed_next(order) or not new: raise ValidationError('Invalid order status transition.')
    if not order.payments.filter(payment_status='VERIFIED').exists(): raise ValidationError('Payment is not verified.')
    if new=='ACCEPTED' and not order.stock_consumed:
        need=defaultdict(Decimal)
        for item in order.items.all():
            for rec in item.menu_item.recipe.all(): need[rec.ingredient_id]+=rec.quantity_required*item.quantity
        ingredients={i.pk:i for i in Ingredient.objects.select_for_update().filter(pk__in=need)}
        if any(ingredients[k].stock_quantity<v for k,v in need.items()): raise ValidationError('Not enough ingredients. Replenish stock first.')
        for k,v in need.items():
            ing=ingredients[k]; ing.stock_quantity-=v; ing.save(update_fields=['stock_quantity'])
        order.stock_consumed=True
    if new=='OUT_FOR_DELIVERY':
        if not order.delivery.rider: raise ValidationError('Assign a rider first.')
        order.delivery.delivery_status='OUT_FOR_DELIVERY'; order.delivery.save()
    if new=='COMPLETED' and order.service_type=='DELIVERY':
        order.delivery.delivery_status='DELIVERED'; order.delivery.delivered_at=timezone.now(); order.delivery.save()
    transition(order,new,actor)

@transaction.atomic
def cancel(order,actor,reason):
    order=Order.objects.select_for_update().get(pk=order.pk)
    if order.order_status not in ['PENDING_PAYMENT','CONFIRMED'] or order.payments.filter(payment_status='PENDING').exists(): raise ValidationError('Order can only be cancelled before acceptance and after pending payments are resolved.')
    order.cancelled_at=timezone.now(); order.cancel_reason=reason
    verified=order.payments.filter(payment_status='VERIFIED').first()
    if verified: Refund.objects.get_or_create(payment=verified,defaults={'refund_amount':verified.amount,'reason':reason})
    transition(order,'CANCELLED',actor,reason)
