from decimal import Decimal
from datetime import timedelta
import io,re,csv
from urllib.parse import urlencode
from functools import wraps
import qrcode
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login,authenticate
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied,ValidationError
from django.db import transaction,IntegrityError
from django.db.models import Sum,Count,Avg,Q
from django.forms import modelform_factory,DateTimeInput,DateInput
from django.http import HttpResponse,JsonResponse,HttpResponseBadRequest
from django.core.paginator import Paginator
from django.shortcuts import render,redirect,get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from .models import *
from .forms import *
from .services import *
from .reservations import available_tables, slot_cards

def role_required(kind):
    def deco(fn):
        @login_required
        @wraps(fn)
        def wrapped(request,*a,**kw):
            active_staff=request.user.role=='STAFF' and StaffProfile.objects.filter(account=request.user,employment_status=True).exists()
            ok={'customer':request.user.role=='CUSTOMER' and not request.user.operator,'staff':request.user.manager or active_staff,'admin':request.user.manager}[kind]
            if not ok: raise PermissionDenied
            return fn(request,*a,**kw)
        return wrapped
    return deco
customer_required=role_required('customer')
staff_required=role_required('staff')
admin_required=role_required('admin')
def non_rider_staff_required(fn):
    @staff_required
    @wraps(fn)
    def wrapped(request,*args,**kwargs):
        if request.user.is_rider: raise PermissionDenied
        return fn(request,*args,**kwargs)
    return wrapped
def error(request,e): messages.error(request,' '.join(e.messages) if isinstance(e,ValidationError) else str(e))
def public_items(): return MenuItem.objects.filter(is_available=True,category__is_active=True).select_related('category')
def home(request):
    return render(request,'restaurant/home.html',{'featured':public_items().filter(featured=True)[:4],'categories':Category.objects.filter(is_active=True),'reviews':Feedback.objects.filter(visibility_status=True).select_related('customer')[:3],'offers':Offer.objects.filter(is_active=True,starts_at__lte=timezone.now(),ends_at__gte=timezone.now())[:2]})
def menu(request):
    items=public_items(); q=request.GET.get('q','').strip(); cat=request.GET.get('category',''); sort=request.GET.get('sort','')
    if q: items=items.filter(Q(name__icontains=q)|Q(description__icontains=q))
    if cat.isdigit(): items=items.filter(category_id=cat)
    if sort=='low': items=items.order_by('price')
    elif sort=='high': items=items.order_by('-price')
    else: items=items.order_by('-featured','name')
    return render(request,'restaurant/menu.html',{'items':items,'categories':Category.objects.filter(is_active=True),'q':q,'cat':cat,'sort':sort})
def detail(request,pk):
    return render(request,'restaurant/detail.html',{'item':get_object_or_404(public_items(),pk=pk)})
def about(request):
    return render(request,'restaurant/about.html')

def contact(request):
    initial={}
    if request.user.is_authenticated:
        initial={'full_name':request.user.get_full_name(),'email':request.user.email,
                 'phone':request.user.phone}
    form=ContactForm(request.POST or None,initial=initial)
    if request.method=='POST' and form.is_valid():
        form.save()
        messages.success(request,'Your message was received. The restaurant team can view it in the contact inbox.')
        return redirect('contact')
    return render(request,'restaurant/contact.html',{
        'form':form, 'contact_email':settings.RESTAURANT_CONTACT_EMAIL,
        'contact_phone':settings.RESTAURANT_CONTACT_PHONE,
        'contact_address':settings.RESTAURANT_ADDRESS,'contact_hours':settings.RESTAURANT_HOURS,
    })

@admin_required
def panel_contacts(request):
    enquiries=ContactMessage.objects.all()
    return render(request,'panel/contacts.html',{
        'enquiries':enquiries,'unread_count':enquiries.filter(is_read=False).count(),
    })

@admin_required
@require_POST
def mark_contact_read(request,pk):
    enquiry=get_object_or_404(ContactMessage,pk=pk)
    enquiry.is_read=True
    enquiry.save(update_fields=['is_read'])
    messages.success(request,'Enquiry marked as read.')
    return redirect('panel_contacts')
def portal(request):
    if request.user.is_authenticated: return redirect('panel' if request.user.operator else 'orders')
    return redirect('login')
def login_view(request):
    if request.user.is_authenticated: return redirect('portal')
    form=AuthenticationForm(request,data=request.POST or None)
    form.fields['username'].label='Email address'
    next_url=request.GET.get('next','')
    if request.method=='POST' and form.is_valid():
        auth_login(request,form.get_user())
        if next_url and url_has_allowed_host_and_scheme(next_url,allowed_hosts={request.get_host()},require_https=request.is_secure()) and not next_url.startswith('/cart/add/'): return redirect(next_url)
        return redirect('panel' if request.user.operator else 'menu')
    if request.method=='POST':
        email=request.POST.get('username','').strip()
        account=Account.objects.filter(Q(email__iexact=email)|Q(username__iexact=email)).first() if email else None
        if email and account is None:
            messages.error(request,'No account was found for this email. Create an account to continue.')
        elif email:
            messages.error(request,'The email or password is incorrect. Please try again.')
        else:
            messages.error(request,'Enter your email and password to sign in.')
        form.errors.clear()
    return render(request,'restaurant/auth.html',{'form':form,'title':'Welcome back','button':'Sign in'})
def register(request):
    if request.user.is_authenticated:return redirect('portal')
    form=RegisterForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        user=form.save(); auth_login(request,user); return redirect('menu')
    return render(request,'restaurant/auth.html',{'form':form,'title':'Create your account','button':'Create account'})
@customer_required
@require_POST
@transaction.atomic
def add_cart(request,pk):
    item=get_object_or_404(public_items(),pk=pk); order=cart_for(request.user)
    try: qty=max(1,min(30,int(request.POST.get('quantity',1))))
    except ValueError: qty=1
    line,created=OrderItem.objects.get_or_create(order=order,menu_item=item,defaults={'quantity':qty,'unit_price':item.price,'item_name':item.name,'line_total':qty*item.price})
    if not created: line.quantity=min(30,line.quantity+qty); line.unit_price=item.price; line.save()
    messages.success(request,f'{item.name} added to your cart.')
    return redirect('cart' if request.POST.get('go')=='cart' else 'menu')
@customer_required
def cart(request):
    order=cart_for(request.user)
    return render(request,'restaurant/cart.html',{'order':order,'summary':totals(order)})
@customer_required
@require_POST
def cart_update(request,pk):
    line=get_object_or_404(OrderItem,pk=pk,order__customer=request.user,order__order_status='DRAFT')
    try: qty=int(request.POST.get('quantity',0))
    except ValueError: qty=-1
    if qty==0: line.delete()
    elif 1<=qty<=30: line.quantity=qty; line.unit_price=line.menu_item.price; line.save()
    else: messages.error(request,'Quantity must be 0 to 30.')
    return redirect('cart')
@customer_required
@transaction.atomic
def checkout(request):
    order=cart_for(request.user)
    if not order.items.exists(): return redirect('cart')
    form=CheckoutForm(request.POST or None,user=request.user,initial={'service_type':'TAKEAWAY','contact_phone':request.user.phone})
    summary=totals(order)
    if request.method=='POST' and form.is_valid():
        d=form.cleaned_data
        try:
            if order.items.filter(Q(menu_item__is_available=False)|Q(menu_item__category__is_active=False)).exists(): raise ValidationError('Remove unavailable items from the cart.')
            offer=None
            if d['coupon']:
                offer=Offer.objects.filter(coupon_code__iexact=d['coupon']).first()
                if not offer: raise ValidationError('Coupon not found.')
            summary=totals(order,d['service_type'],offer)
            if summary['total_amount']<=0: raise ValidationError('Total must be positive for UPI payment.')
            for line in order.items.select_related('menu_item'):
                line.unit_price=line.menu_item.price; line.item_name=line.menu_item.name; line.save()
            for k,v in summary.items(): setattr(order,k,v)
            order.service_type=d['service_type']; order.booking=d['booking'] if order.service_type=='DINE_IN' else None; order.pickup_at=d['pickup_at'] if order.service_type=='TAKEAWAY' else None
            order.offer=offer; order.note=d['note']; order.placed_at=timezone.now(); order.save()
            if order.service_type=='DELIVERY': Delivery.objects.create(order=order,delivery_address=d['delivery_address'],contact_phone=d['contact_phone'])
            transition(order,'PENDING_PAYMENT',request.user,'Order placed; awaiting UPI verification')
            return redirect('payment',pk=order.pk)
        except ValidationError as e: error(request,e)
    return render(request,'restaurant/checkout.html',{'form':form,'order':order,'summary':summary,'tax_rate':setting('tax_percent','5'),'delivery_fee':setting('delivery_fee','40')})
@customer_required
@transaction.atomic
def bookings(request):
    # GET is a read-only availability preview; POST revalidates the slot.
    data=request.POST if request.method=='POST' else request.GET if any(
        k in request.GET for k in ('start_at','end_at','guest_count')) else None
    form=BookingForm(data)
    cards=[]
    slot=None
    if form.is_bound and form.is_valid():
        d=form.cleaned_data
        start,end,guests=d['start_at'],d['end_at'],d['guest_count']
        slot={'start_at':start,'end_at':end,'guest_count':guests,
              'start_value':timezone.localtime(start).strftime('%Y-%m-%dT%H:%M'),
              'end_value':timezone.localtime(end).strftime('%Y-%m-%dT%H:%M')}
        if request.method=='POST':
            choices=available_tables(start,end,guests)
            preference=request.POST.get('table','').strip()
            preferred=None
            if preference:
                if not preference.isdigit():
                    messages.error(request,'Choose a valid table.')
                else:
                    preferred=choices.filter(pk=preference).first()
                    if preferred is None:
                        messages.error(request,'That table is no longer available for this slot. Please choose another.')
            if not choices.exists():
                messages.error(request,'No suitable table is available for that slot.')
            elif not preference or preferred is not None:
                b=form.save(False)
                b.customer=request.user
                b.table=preferred  # preference only; staff approves and assigns a table
                b.full_clean()
                b.save()
                messages.success(request,'Booking requested. Your table is reserved only after staff approval.')
                return redirect('bookings')
        cards=slot_cards(start,end,guests)
    return render(request,'restaurant/bookings.html',{
        'form':form,'slot':slot,'cards':cards,
        'available_count':sum(c['status']=='AVAILABLE' for c in cards),
        'bookings':request.user.bookings.order_by('-start_at'),
    })

@customer_required
@require_POST
@transaction.atomic
def cancel_booking(request,pk):
    b=get_object_or_404(Booking.objects.select_for_update(),pk=pk,customer=request.user)
    if b.booking_status in ['PENDING','APPROVED'] and not b.order_set.exclude(order_status__in=['DRAFT','CANCELLED']).exists():
        b.booking_status='CANCELLED'; b.save(); messages.success(request,'Booking cancelled. Any reserved slot has been released.')
    else: messages.error(request,'This booking cannot be cancelled.')
    return redirect('bookings')
def upi_uri(order):
    return 'upi://pay?'+urlencode({'pa':settings.UPI_ID,'pn':settings.UPI_NAME,'am':f'{order.total_amount:.2f}','cu':'INR','tn':order.order_number})
@customer_required
def payment(request,pk):
    order=get_object_or_404(Order,pk=pk,customer=request.user,order_status='PENDING_PAYMENT')
    pending=order.payments.filter(payment_status='PENDING').first()
    if request.method=='POST' and not pending:
        ref=request.POST.get('reference','').strip().upper()
        if not re.fullmatch(r'[A-Z0-9]{6,35}',ref): messages.error(request,'Enter a valid 6–35 character bank transaction reference.')
        else:
            try:
                Payment.objects.create(order=order,transaction_ref=ref,amount=order.total_amount)
                messages.success(request,'Reference submitted. Payment must be verified by the restaurant.')
                return redirect('order_detail',pk=pk)
            except IntegrityError: messages.error(request,'This reference is already recorded or a payment is pending.')
    return render(request,'restaurant/payment.html',{'order':order,'pending':pending,'upi':upi_uri(order),'payee':settings.UPI_NAME,'upi_id':settings.UPI_ID})
@customer_required
def qr(request,pk):
    order=get_object_or_404(Order,pk=pk,customer=request.user,order_status='PENDING_PAYMENT')
    b=io.BytesIO(); qrcode.make(upi_uri(order)).save(b,format='PNG')
    response=HttpResponse(b.getvalue(),content_type='image/png');response['Cache-Control']='no-store';return response
@customer_required
def orders(request):
    return render(request,'restaurant/orders.html',{'orders':request.user.orders.exclude(order_status='DRAFT')})
@customer_required
def order_detail(request,pk):
    order=get_object_or_404(Order,pk=pk,customer=request.user); return render(request,'restaurant/order.html',{'order':order,'payments':order.payments.all(),'form':FeedbackForm(),'payment_pending':order.payments.filter(payment_status='PENDING').exists(),'can_cancel':order.order_status in ['PENDING_PAYMENT','CONFIRMED'] and not order.payments.filter(payment_status='PENDING').exists()})
@customer_required
def track(request,pk):
    o=get_object_or_404(Order,pk=pk,customer=request.user); return JsonResponse({'status':o.order_status,'label':o.get_order_status_display(),'payment_pending':o.payments.filter(payment_status='PENDING').exists()})
@customer_required
def bill(request,pk):
    return render(request,'restaurant/bill.html',{'order':get_object_or_404(Order,pk=pk,customer=request.user),'verified':Payment.objects.filter(order_id=pk,order__customer=request.user,payment_status='VERIFIED').first()})
@customer_required
@require_POST
def cancel_order(request,pk):
    o=get_object_or_404(Order,pk=pk,customer=request.user)
    try: cancel(o,request.user,request.POST.get('reason','Customer cancellation')[:250]); messages.success(request,'Order cancelled. A refund is requested if payment was verified.')
    except ValidationError as e: error(request,e)
    return redirect('order_detail',pk=pk)
@customer_required
@require_POST
def review(request,pk):
    o=get_object_or_404(Order,pk=pk,customer=request.user,order_status='COMPLETED'); f=FeedbackForm(request.POST)
    if f.is_valid() and not Feedback.objects.filter(order=o).exists():
        obj=f.save(False); obj.order=o; obj.customer=request.user; obj.save(); messages.success(request,'Thank you for your review!')
    else: messages.error(request,'One valid review per completed order is allowed.')
    return redirect('order_detail',pk=pk)
@customer_required
def profile(request):
    form=ProfileForm(request.POST or None,instance=request.user)
    if request.method=='POST' and form.is_valid(): form.save(); messages.success(request,'Profile saved.'); return redirect('profile')
    return render(request,'restaurant/profile.html',{'form':form})

def panel_context(request):
    if request.user.is_rider:
        deliveries=Delivery.objects.filter(rider__account=request.user).exclude(order__order_status='CANCELLED').select_related('order','order__customer').order_by('-assigned_at')
        return {
            'is_rider':True,
            'rider_assigned_count':deliveries.filter(delivery_status='ASSIGNED').count(),
            'rider_out_count':deliveries.filter(delivery_status='OUT_FOR_DELIVERY').count(),
            'rider_delivered_count':deliveries.filter(delivery_status='DELIVERED').count(),
            'recent':[d.order for d in deliveries[:8]],
        }
    qs=Order.objects.exclude(order_status='DRAFT')
    return {'is_rider':False,'order_count':qs.count(),'pending_count':qs.filter(order_status='PENDING_PAYMENT').count(),'kitchen_count':qs.filter(order_status__in=['CONFIRMED','ACCEPTED','PREPARING','READY']).count(),'completed_count':qs.filter(order_status='COMPLETED').count(),'revenue':Payment.objects.filter(payment_status='VERIFIED').aggregate(n=Sum('amount'))['n'] or 0,'refund_total':Refund.objects.filter(refund_status='PROCESSED').aggregate(n=Sum('refund_amount'))['n'] or 0,'average':Feedback.objects.aggregate(n=Avg('rating'))['n'] or 0,'recent':qs[:8],'low_stock':Ingredient.objects.filter(stock_quantity__lte=models.F('low_stock_threshold')),'bookings_count':Booking.objects.filter(booking_status='PENDING').count()}
@staff_required
def panel(request):
    return render(request,'panel/dashboard.html',panel_context(request))
@staff_required
def panel_profile(request):
    form_class=BasicProfileForm if request.user.manager else ProfileForm
    form=form_class(request.POST or None,instance=request.user)
    if request.method=='POST' and form.is_valid():
        form.save()
        messages.success(request,'Your profile was saved.')
        return redirect('panel_profile')
    return render(request,'panel/profile.html',{'form':form})
@staff_required
def panel_orders(request):
    qs=Order.objects.exclude(order_status='DRAFT').select_related('customer','booking')
    if request.user.is_rider: qs=qs.filter(service_type='DELIVERY',delivery__rider__account=request.user)
    status=request.GET.get('status','')
    customer=request.GET.get('customer','')
    if customer.isdigit() and request.user.manager: qs=qs.filter(customer_id=customer)
    if status in [x[0] for x in Order.Status.choices]: qs=qs.filter(order_status=status)
    rows=[(o,allowed_next(o)) for o in qs[:250]]
    return render(request,'panel/orders.html',{'rows':rows,'statuses':Order.Status.choices,'selected':status})
@staff_required
def panel_order(request,pk):
    qs=Order.objects.exclude(order_status='DRAFT')
    if request.user.is_rider: qs=qs.filter(service_type='DELIVERY',delivery__rider__account=request.user)
    order=get_object_or_404(qs,pk=pk)
    return render(request,'panel/order.html',{'order':order,'next_status':allowed_next(order),'payments':order.payments.all(),'riders':StaffProfile.objects.filter(job_role='Rider',employment_status=True,account__is_active=True)})
@staff_required
@require_POST
def advance_order(request,pk):
    qs=Order.objects.all()
    if request.user.is_rider: qs=qs.filter(service_type='DELIVERY',delivery__rider__account=request.user)
    o=get_object_or_404(qs,pk=pk)
    if request.user.is_rider and request.POST.get('status') not in ['OUT_FOR_DELIVERY','COMPLETED']:
        messages.error(request,'Riders can update only their assigned delivery status.')
        return redirect('panel_order',pk=pk)
    try: advance(o,request.user,request.POST.get('status')); messages.success(request,'Order updated.')
    except ValidationError as e: error(request,e)
    return redirect('panel_order',pk=pk)
@admin_required
@require_POST
def admin_cancel(request,pk):
    o=get_object_or_404(Order,pk=pk)
    try: cancel(o,request.user,request.POST.get('reason','Restaurant cancellation')[:250]); messages.success(request,'Cancellation recorded.')
    except ValidationError as e: error(request,e)
    return redirect('panel_order',pk=pk)
@admin_required
def panel_payments(request):
    return render(request,'panel/payments.html',{'payments':Payment.objects.select_related('order','order__customer').order_by('-attempted_at'),'refunds':Refund.objects.select_related('payment__order').order_by('-requested_at')})
@admin_required
@require_POST
@transaction.atomic
def verify_payment(request,pk):
    p=get_object_or_404(Payment.objects.select_for_update(),pk=pk,payment_status='PENDING')
    o=Order.objects.select_for_update().get(pk=p.order_id)
    action=request.POST.get('action')
    if action=='verify':
        if o.order_status!='PENDING_PAYMENT' or p.amount!=o.total_amount or o.payments.filter(payment_status='VERIFIED').exists() or request.POST.get('bank_checked')!='yes':
            messages.error(request,'Check the bank statement, order amount and reference first.')
        else:
            p.payment_status='VERIFIED'; p.paid_at=timezone.now(); p.verified_by=request.user;p.save()
            transition(o,'CONFIRMED',request.user,'Bank transfer verified manually')
            messages.success(request,'Payment verified. Order sent to kitchen.')
    elif action=='reject':
        p.payment_status='REJECTED'; p.verified_by=request.user;p.save()
        messages.success(request,'Rejected reference. Customer may retry.')
    return redirect('panel_payments')
@admin_required
@require_POST
def process_refund(request,pk):
    r=get_object_or_404(Refund,pk=pk,refund_status='REQUESTED')
    if request.POST.get('action')=='reject': r.refund_status='REJECTED';r.save();messages.success(request,'Refund request rejected.')
    elif request.POST.get('action')=='process':
        ref=request.POST.get('reference','').strip().upper()
        if not re.fullmatch(r'[A-Z0-9]{6,35}',ref) or request.POST.get('bank_checked')!='yes' or r.refund_amount>r.payment.amount: messages.error(request,'Transfer the refund externally and enter its unique reference.')
        else:
            try:
                r.refund_ref=ref;r.refund_status='PROCESSED';r.processed_at=timezone.now();r.save();messages.success(request,'External refund recorded.')
            except IntegrityError: messages.error(request,'Refund reference already used.')
    return redirect('panel_payments')
@non_rider_staff_required
def panel_bookings(request):
    now=timezone.now()
    # Default to the next 90 minutes, showing physical status as a separate line.
    start=now.replace(second=0,microsecond=0)
    end=start+timedelta(minutes=90)
    form=ReservationWindowForm(
        request.GET if 'start_at' in request.GET or 'end_at' in request.GET else None,
        initial={'start_at':start,'end_at':end},
    )
    if form.is_bound and form.is_valid():
        start,end=form.cleaned_data['start_at'],form.cleaned_data['end_at']
    cards=slot_cards(start,end,staff=True)
    booking_rows=[]
    for b in Booking.objects.select_related('customer','table').order_by('-start_at'):
        choices=[]
        if b.booking_status=='PENDING' and b.end_at>now:
            choices=list(available_tables(b.start_at,b.end_at,b.guest_count,exclude_booking=b.pk))
        booking_rows.append({
            'booking':b,'choices':choices,
            'can_seat':b.booking_status=='APPROVED' and b.start_at<=now<b.end_at
                and b.table_id and b.table.table_status=='AVAILABLE'
                and not Booking.objects.filter(table_id=b.table_id,booking_status='SEATED').exclude(pk=b.pk).exists(),
            'expired':b.end_at<=now,
        })
    return render(request,'panel/bookings.html',{
        'rows':booking_rows,'cards':cards,'slot_form':form,'slot_start':start,'slot_end':end,
        'counts':{state.lower():sum(c['status']==state for c in cards) for state in
                  ('AVAILABLE','RESERVED','OCCUPIED','CLEANING')},
    })

@non_rider_staff_required
@require_POST
@transaction.atomic
def update_booking(request,pk):
    b=get_object_or_404(Booking.objects.select_for_update(),pk=pk)
    old=b.booking_status; target=request.POST.get('status')
    allowed={'PENDING':['APPROVED','CANCELLED'],'APPROVED':['SEATED','CANCELLED'],'SEATED':['COMPLETED']}
    if target not in allowed.get(old,[]):
        messages.error(request,'Invalid booking transition.');return redirect('panel_bookings')
    if target=='CANCELLED' and b.order_set.exclude(order_status__in=['DRAFT','CANCELLED']).exists():
        messages.error(request,'Cancel the active order before cancelling its booking.');return redirect('panel_bookings')
    now=timezone.now()
    if target=='APPROVED':
        if b.end_at<=now:
            messages.error(request,'This booking slot has expired.');return redirect('panel_bookings')
        table_id=request.POST.get('table','')
        if not table_id.isdigit():
            messages.error(request,'Select a table available for this slot.');return redirect('panel_bookings')
        table=available_tables(b.start_at,b.end_at,b.guest_count,exclude_booking=b.pk).select_for_update().filter(pk=table_id).first()
        if table is None:
            messages.error(request,'This table is unavailable for the requested time slot or has insufficient seats.');return redirect('panel_bookings')
        b.table=table
        b.assigned_by=request.user
    if target=='SEATED':
        if not b.start_at<=now<b.end_at:
            messages.error(request,'Seat guests only during their approved reservation time.');return redirect('panel_bookings')
        table=RestaurantTable.objects.select_for_update().filter(pk=b.table_id,table_status='AVAILABLE').first()
        if table is None or Booking.objects.filter(table_id=b.table_id,booking_status='SEATED').exclude(pk=b.pk).exists():
            messages.error(request,'Table is occupied or needs cleaning.');return redirect('panel_bookings')
    b.booking_status=target
    try:
        b.full_clean();b.save()
        if target in ['SEATED','COMPLETED'] and b.table:
            b.table.table_status='OCCUPIED' if target=='SEATED' else 'CLEANING'
            b.table.last_updated_by=request.user;b.table.save()
        messages.success(request,'Reservation cancelled; slot released.' if target=='CANCELLED' else 'Booking updated.')
    except ValidationError as e: error(request,e)
    return redirect('panel_bookings')

@non_rider_staff_required
@require_POST
@transaction.atomic
def table_clean(request,pk):
    t=get_object_or_404(RestaurantTable.objects.select_for_update(),pk=pk)
    if t.table_status=='CLEANING':
        t.table_status='AVAILABLE'; t.last_updated_by=request.user;t.save()
        messages.success(request,'Table cleaned. Its future reservations remain reserved.')
    else: messages.error(request,'Only a vacated table can be marked clean.')
    return redirect('panel_bookings')
@staff_required
def panel_delivery(request):
    qs=Delivery.objects.exclude(order__order_status='CANCELLED').select_related('order','rider','order__customer')
    if request.user.is_rider: qs=qs.filter(rider__account=request.user)
    return render(request,'panel/delivery.html',{'deliveries':qs,'riders':StaffProfile.objects.filter(job_role='Rider',employment_status=True,account__is_active=True)})
@staff_required
@require_POST
def assign_rider(request,pk):
    if request.user.is_rider: raise PermissionDenied
    d=get_object_or_404(Delivery,pk=pk)
    if d.order.order_status not in ['CONFIRMED','ACCEPTED','PREPARING','READY']: messages.error(request,'Assign a rider only for active paid orders.')
    else:
        d.rider=get_object_or_404(StaffProfile,pk=request.POST.get('rider'),job_role='Rider',employment_status=True,account__is_active=True)
        d.delivery_status='ASSIGNED';d.assigned_at=timezone.now();d.save();messages.success(request,'Rider assigned.')
    return redirect('panel_delivery')
@non_rider_staff_required
def panel_feedback(request):
    return render(request,'panel/feedback.html',{'feedback':Feedback.objects.select_related('order','customer').prefetch_related('responses').order_by('-created_at')})
@non_rider_staff_required
@require_POST
def reply_feedback(request,pk):
    f=get_object_or_404(Feedback,pk=pk); action=request.POST.get('action')
    if action=='visibility':
        if not request.user.manager: raise PermissionDenied
        f.visibility_status=not f.visibility_status;f.save()
    else:
        reply=request.POST.get('reply','').strip()
        if reply and len(reply)<=1000: FeedbackResponse.objects.create(feedback=f,responder=request.user,response_text=reply);messages.success(request,'Response saved.')
        else:messages.error(request,'Enter a response up to 1000 characters.')
    return redirect('panel_feedback')
@staff_required
def panel_attendance(request):
    if request.user.manager: rows=Attendance.objects.select_related('staff__account').order_by('-attendance_date')[:200]
    else: rows=Attendance.objects.filter(staff__account=request.user).order_by('-attendance_date')[:200]
    return render(request,'panel/attendance.html',{'rows':rows})
@staff_required
@require_POST
def attendance_action(request):
    staff=get_object_or_404(StaffProfile,account=request.user,employment_status=True)
    a,_=Attendance.objects.get_or_create(staff=staff,attendance_date=timezone.localdate())
    if not a.check_in: a.check_in=timezone.now();a.save();messages.success(request,'Checked in.')
    elif not a.check_out: a.check_out=timezone.now();a.save();messages.success(request,'Checked out.')
    else: messages.info(request,'Attendance already completed today.')
    return redirect('panel_attendance')
@admin_required
def panel_people(request):
    return render(request,'panel/people.html',{'customers':Account.objects.filter(role='CUSTOMER',is_superuser=False).annotate(order_count=Count('orders',filter=~Q(orders__order_status='DRAFT'))),'staff':StaffProfile.objects.select_related('account')})
@admin_required
def create_staff(request):
    f=StaffCreateForm(request.POST or None)
    if request.method=='POST' and f.is_valid():
        f.save();messages.success(request,'Staff account created.');return redirect('panel_people')
    return render(request,'panel/form.html',{'form':f,'title':'Add staff member','back':'panel_people'})
@admin_required
@require_POST
def toggle_account(request,pk):
    u=get_object_or_404(Account,pk=pk,role__in=['CUSTOMER','STAFF'],is_superuser=False)
    u.is_active=not u.is_active;u.save(update_fields=['is_active']);messages.success(request,'Account status changed.')
    return redirect('panel_people')
# Catalog administration with an explicit allowlist of model fields.
CATALOG={
 'categories':(Category,['name','description','is_active'],['name','is_active']),
 'menu':(MenuItem,['category','name','description','price','image','photo_index','is_available','featured','spicy','prep_minutes'],['name','category','price','is_available','featured']),
 'ingredients':(Ingredient,['name','stock_quantity','unit','low_stock_threshold'],['name','stock_quantity','unit','low_stock_threshold']),
 'recipes':(Recipe,['menu_item','ingredient','quantity_required'],['menu_item','ingredient','quantity_required']),
 'offers':(Offer,['name','coupon_code','offer_type','discount_type','discount_value','min_order_amount','starts_at','ends_at','is_active'],['name','coupon_code','discount_value','discount_type','is_active']),
 'combo-items':(OfferItem,['offer','menu_item','required_quantity'],['offer','menu_item','required_quantity']),
 'tables':(RestaurantTable,['table_number','capacity'],['table_number','capacity','table_status']),
 'staff-profiles':(StaffProfile,['job_role','hire_date','employment_status'],['account','job_role','employment_status']),
 'settings':(SystemSetting,['setting_value'],['setting_key','setting_value']),
}
CATALOG_LABELS={
    'menu':('Menu items','Manage dishes, prices and availability.'),
    'categories':('Categories','Organize the menu into dining categories.'),
    'ingredients':('Ingredients','Monitor ingredient quantities and low-stock levels.'),
    'recipes':('Recipes','View ingredient requirements for each dish.'),
    'offers':('Offers','Manage promotions and coupon availability.'),
    'combo-items':('Combo rules','Configure the items required for offers.'),
    'tables':('Restaurant tables','View capacity, physical state and upcoming reservations.'),
    'staff-profiles':('Staff profiles','Manage roles and employment status.'),
    'settings':('Restaurant settings','Manage configured rates and amounts.'),
}
CATALOG_SEARCH={
    'menu':['name','description','category__name'],
    'categories':['name','description'],
    'ingredients':['name','unit'],
    'recipes':['menu_item__name','ingredient__name'],
    'offers':['name','coupon_code'],
    'combo-items':['offer__name','offer__coupon_code','menu_item__name'],
    'tables':['table_number'],
    'staff-profiles':['account__first_name','account__last_name','account__email','job_role'],
    'settings':['setting_key','setting_value'],
}
CATALOG_STATE={'menu':'is_available','categories':'is_active','offers':'is_active','staff-profiles':'employment_status'}
CATALOG_TOGGLE={'menu','categories','offers'}

def catalog_stats(kind, model):
    total=model.objects.count()
    state=CATALOG_STATE.get(kind)
    active=model.objects.filter(**{state:True}).count() if state else None
    return {'total':total,'active':active,'inactive':total-active if active is not None else None,
            'featured':model.objects.filter(featured=True).count() if kind=='menu' else None}

@non_rider_staff_required
def catalog(request,kind):
    if kind not in CATALOG: raise PermissionDenied
    if not request.user.manager and kind not in ['ingredients','recipes']: raise PermissionDenied
    model,fields,columns=CATALOG[kind]
    title,description=CATALOG_LABELS[kind]
    headers=[model._meta.get_field(k).verbose_name.title() for k in columns]
    labels={'menu':{'name':'Dish','is_available':'Availability','featured':'Featured'},
            'categories':{'is_active':'Status'},'offers':{'is_active':'Status'},
            'staff-profiles':{'employment_status':'Employment'}}
    headers=[labels.get(kind,{}).get(k,h) for k,h in zip(columns,headers)]
    q=request.GET.get('q','').strip()[:120]
    state=request.GET.get('state','')
    category=request.GET.get('category','')
    qs=model.objects.all().order_by('pk')
    if kind=='menu': qs=qs.select_related('category')
    elif kind=='recipes': qs=qs.select_related('menu_item','ingredient')
    elif kind=='combo-items': qs=qs.select_related('offer','menu_item')
    elif kind=='staff-profiles': qs=qs.select_related('account')
    if q:
        query=Q()
        for field in CATALOG_SEARCH[kind]: query |= Q(**{field+'__icontains':q})
        qs=qs.filter(query)
    state_field=CATALOG_STATE.get(kind)
    if state_field and state in ('active','inactive'):
        qs=qs.filter(**{state_field:state=='active'})
    else: state=''
    if kind=='menu' and category.isdigit(): qs=qs.filter(category_id=category)
    else: category=''
    stats=catalog_stats(kind,model)
    cards={}
    if kind=='tables':
        headers=['Table number','Capacity','Physical status now','Next reservation']
        cards={c['table'].pk:c for c in slot_cards(timezone.now(),timezone.now()+timedelta(minutes=90),staff=True)}
    page=Paginator(qs,12).get_page(request.GET.get('page'))
    rows=[]
    for obj in page.object_list:
        cells=[]
        if kind=='tables':
            c=cards.get(obj.pk,{})
            b=c.get('next_booking')
            upcoming=('Reserved · '+timezone.localtime(b.start_at).strftime('%d %b, %I:%M %p')+
                    ' – '+timezone.localtime(b.end_at).strftime('%d %b, %I:%M %p')) if b else 'No upcoming reservation'
            cells=[{'label':headers[0],'type':'text','value':obj.table_number},
                   {'label':headers[1],'type':'text','value':str(obj.capacity)+' seats'},
                   {'label':headers[2],'type':'status','value':obj.get_table_status_display(),'status':obj.table_status.lower()},
                   {'label':headers[3],'type':'text','value':upcoming}]
        else:
            for name,label in zip(columns,headers):
                value=getattr(obj,name)
                cell={'label':label,'type':'text','value':value}
                if kind=='menu' and name=='name': cell['type']='dish'
                elif name=='featured': cell['type']='featured'
                elif name==state_field:
                    cell['type']='switch' if kind in CATALOG_TOGGLE and request.user.manager else 'boolean'
                elif kind=='menu' and name=='category': cell['type']='category'
                elif kind=='menu' and name=='price': cell['type']='money'
                elif kind=='ingredients' and name=='stock_quantity':
                    cell['type']='stock';cell['low']=value<=obj.low_stock_threshold
                elif getattr(obj,'get_'+name+'_display',None):
                    cell['value']=getattr(obj,'get_'+name+'_display')()
                cells.append(cell)
        rows.append({'pk':obj.pk,'item':obj,'cells':cells})
    params={k:v for k,v in {'q':q,'state':state,'category':category}.items() if v}
    prefix=urlencode(params)
    pages=[]
    for n in page.paginator.get_elided_page_range(page.number,on_each_side=1,on_ends=1):
        pages.append({'number':n,'ellipsis':n==page.paginator.ELLIPSIS,
                      'url':'?'+(prefix+'&' if prefix else '')+'page='+str(n)})
    return render(request,'panel/catalog.html',{
        'title':title,'description':description,'rows':rows,'headers':headers,'kind':kind,
        'can_add':kind not in ['settings','staff-profiles'],'stats':stats,
        'state_field':state_field,'q':q,'selected_state':state,'selected_category':category,
        'categories':Category.objects.order_by('name') if kind=='menu' else [],
        'page':page,'pages':pages,'query_prefix':prefix+'&' if prefix else '',
        'colspan':len(headers)+(1 if request.user.manager else 0),
        'is_filtered':bool(q or state or category),
    })
@admin_required
def catalog_edit(request,kind,pk=None):
    if kind not in CATALOG: raise PermissionDenied
    model,fields,_=CATALOG[kind]
    if not pk and kind in ['settings','staff-profiles']: raise PermissionDenied
    obj=get_object_or_404(model,pk=pk) if pk else None
    f=modelform_factory(model,fields=fields,widgets={k:(DateInput(format='%Y-%m-%d',attrs={'type':'date'}) if k=='hire_date' else DateTimeInput(format='%Y-%m-%dT%H:%M',attrs={'type':'datetime-local'})) for k in fields if k in ['starts_at','ends_at','hire_date']})(request.POST or None,request.FILES or None,instance=obj)
    if request.method=='POST' and f.is_valid():
        result=f.save(False)
        if kind=='settings':
            try:
                val=Decimal(result.setting_value)
                if not val.is_finite() or val<0 or (result.setting_key=='tax_percent' and val>100): raise ValueError
                result.updated_by=request.user
            except Exception: f.add_error('setting_value','Enter a valid non-negative rate or amount.');result=None
        if result is not None: result.save();messages.success(request,'Changes saved.');return redirect('catalog',kind=kind)
    return render(request,'panel/form.html',{'form':f,'title':('Edit ' if pk else 'Add ')+kind.replace('-',' '),'catalog_kind':kind})
@admin_required
@require_POST
@transaction.atomic
def catalog_remove(request,kind,pk):
    if kind not in CATALOG_TOGGLE: raise PermissionDenied
    model=CATALOG[kind][0]
    obj=get_object_or_404(model.objects.select_for_update(),pk=pk)
    field=CATALOG_STATE[kind]
    desired=request.POST.get('enabled')
    if desired is not None and desired not in ('0','1'):
        return HttpResponseBadRequest('Invalid availability state.')
    enabled=(desired=='1') if desired is not None else not getattr(obj,field)
    setattr(obj,field,enabled)
    obj.save(update_fields=[field])
    text=('Availability' if kind=='menu' else 'Status')+' updated.'
    if request.headers.get('Accept')=='application/json':
        return JsonResponse({'enabled':enabled,'message':text,'stats':catalog_stats(kind,model)})
    messages.success(request,text)
    return redirect('catalog',kind=kind)
@admin_required
def reports(request):
    c=panel_context(request)
    c['popular']=OrderItem.objects.filter(order__order_status='COMPLETED').values('item_name').annotate(quantity=Sum('quantity'),sales=Sum('line_total')).order_by('-quantity')[:10]
    c['services']=list(Order.objects.exclude(order_status='DRAFT').values('service_type').annotate(count=Count('id')))
    for row in c['services']: row['percent']=round(100*row['count']/max(c['order_count'],1))
    return render(request,'panel/reports.html',c)
@admin_required
def export(request,kind):
    mapping={
        'orders':(['Number','Customer','Service','Status','Total','Placed'],Order.objects.exclude(order_status='DRAFT').values_list('order_number','customer__email','service_type','order_status','total_amount','placed_at')),
        'payments':(['Order','Amount','Status','Reference','Paid at'],Payment.objects.values_list('order__order_number','amount','payment_status','transaction_ref','paid_at')),
        'menu':(['Item','Category','Price','Available'],MenuItem.objects.values_list('name','category__name','price','is_available')),
        'staff':(['Email','Role','Date','Check in','Check out'],Attendance.objects.values_list('staff__account__email','staff__job_role','attendance_date','check_in','check_out')),
        'feedback':(['Order','Rating','Review'],Feedback.objects.values_list('order__order_number','rating','review_text')),
    }
    if kind not in mapping: raise PermissionDenied
    res=HttpResponse(content_type='text/csv');res['Content-Disposition']=f'attachment; filename="copper-{kind}.csv"'; w=csv.writer(res); header,rows=mapping[kind];w.writerow(header)
    for row in rows: w.writerow([("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v) for v in row])
    return res
