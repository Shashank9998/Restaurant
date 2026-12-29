from decimal import Decimal
import uuid
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

class Account(AbstractUser):
    class Role(models.TextChoices):
        CUSTOMER='CUSTOMER','Customer'
        STAFF='STAFF','Staff'
        ADMIN='ADMIN','Administrator'
    email=models.EmailField(unique=True)
    phone=models.CharField(max_length=20,blank=True)
    date_of_birth=models.DateField(null=True,blank=True)
    address_line_1=models.CharField(max_length=160,blank=True)
    address_line_2=models.CharField(max_length=160,blank=True)
    city=models.CharField(max_length=80,blank=True)
    state=models.CharField(max_length=80,blank=True)
    postal_code=models.CharField(max_length=12,blank=True)
    role=models.CharField(max_length=12,choices=Role.choices,default=Role.CUSTOMER)
    def __str__(self): return self.get_full_name() or self.email
    @property
    def manager(self): return self.is_superuser or self.role==self.Role.ADMIN
    @property
    def operator(self): return self.manager or self.role==self.Role.STAFF
    @property
    def is_rider(self):
        try:
            profile=self.staff_profile
        except StaffProfile.DoesNotExist:
            return False
        return self.role==self.Role.STAFF and profile.employment_status and profile.job_role=='Rider'

class StaffProfile(models.Model):
    account=models.OneToOneField(Account,on_delete=models.PROTECT,related_name='staff_profile')
    job_role=models.CharField(max_length=50,choices=[(x,x) for x in ['Kitchen','Service','Rider','Manager','Cashier']])
    hire_date=models.DateField(default=timezone.localdate)
    employment_status=models.BooleanField(default=True)
    def __str__(self): return str(self.account)+' · '+self.job_role

class Attendance(models.Model):
    staff=models.ForeignKey(StaffProfile,on_delete=models.PROTECT)
    attendance_date=models.DateField(default=timezone.localdate)
    check_in=models.DateTimeField(null=True,blank=True)
    check_out=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['staff','attendance_date'],name='one_attendance_per_day')]
    def __str__(self): return f'{self.staff} · {self.attendance_date}'

class Category(models.Model):
    name=models.CharField(max_length=80,unique=True)
    description=models.TextField(blank=True)
    is_active=models.BooleanField(default=True)
    def __str__(self): return self.name

class MenuItem(models.Model):
    category=models.ForeignKey(Category,on_delete=models.PROTECT,related_name='items')
    name=models.CharField(max_length=120)
    description=models.TextField()
    price=models.DecimalField(max_digits=9,decimal_places=2,validators=[MinValueValidator(Decimal('0.01'))])
    image=models.ImageField(upload_to='menu/',null=True,blank=True)
    photo_index=models.PositiveSmallIntegerField(default=0,validators=[MaxValueValidator(11)])
    is_available=models.BooleanField(default=True)
    featured=models.BooleanField(default=False)
    spicy=models.BooleanField(default=False)
    prep_minutes=models.PositiveSmallIntegerField(default=20)
    def __str__(self): return self.name

class Ingredient(models.Model):
    name=models.CharField(max_length=100,unique=True)
    stock_quantity=models.DecimalField(max_digits=12,decimal_places=3,validators=[MinValueValidator(0)])
    unit=models.CharField(max_length=30,default='kg')
    low_stock_threshold=models.DecimalField(max_digits=12,decimal_places=3,default=2,validators=[MinValueValidator(0)])
    def __str__(self): return f'{self.name} ({self.stock_quantity} {self.unit})'

class Recipe(models.Model):
    menu_item=models.ForeignKey(MenuItem,on_delete=models.PROTECT,related_name='recipe')
    ingredient=models.ForeignKey(Ingredient,on_delete=models.PROTECT)
    quantity_required=models.DecimalField(max_digits=9,decimal_places=3,validators=[MinValueValidator(Decimal('.001'))])
    class Meta:
        constraints=[models.UniqueConstraint(fields=['menu_item','ingredient'],name='unique_recipe')]
    def __str__(self): return f'{self.menu_item} / {self.ingredient.name}'

class Offer(models.Model):
    name=models.CharField(max_length=100)
    coupon_code=models.CharField(max_length=30,unique=True)
    offer_type=models.CharField(max_length=20,choices=[('COUPON','Coupon'),('COMBO','Combo')],default='COUPON')
    discount_type=models.CharField(max_length=10,choices=[('PERCENT','Percent'),('FIXED','Fixed')])
    discount_value=models.DecimalField(max_digits=9,decimal_places=2,validators=[MinValueValidator(Decimal('.01'))])
    min_order_amount=models.DecimalField(max_digits=9,decimal_places=2,default=0,validators=[MinValueValidator(0)])
    starts_at=models.DateTimeField(default=timezone.now)
    ends_at=models.DateTimeField()
    is_active=models.BooleanField(default=True)
    def __str__(self): return self.coupon_code
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.discount_type=='PERCENT' and self.discount_value and self.discount_value>100: raise ValidationError('Percentage cannot exceed 100.')
        if self.starts_at and self.ends_at and self.ends_at<=self.starts_at: raise ValidationError('End date must be after start.')

class OfferItem(models.Model):
    offer=models.ForeignKey(Offer,on_delete=models.CASCADE,related_name='requirements')
    menu_item=models.ForeignKey(MenuItem,on_delete=models.PROTECT)
    required_quantity=models.PositiveIntegerField(default=1,validators=[MinValueValidator(1)])
    class Meta:
        constraints=[models.UniqueConstraint(fields=['offer','menu_item'],name='unique_offer_item')]
    def __str__(self): return f'{self.offer}: {self.menu_item}'

class RestaurantTable(models.Model):
    table_number=models.CharField(max_length=20,unique=True)
    capacity=models.PositiveIntegerField(validators=[MinValueValidator(1)])
    # Physical status only. Reservation status is derived from the selected time slot.
    table_status=models.CharField(max_length=14,choices=[(x,x.title()) for x in ['AVAILABLE','OCCUPIED','CLEANING']],default='AVAILABLE')
    last_updated_by=models.ForeignKey(Account,null=True,blank=True,on_delete=models.SET_NULL)
    updated_at=models.DateTimeField(auto_now=True)
    def __str__(self): return f'Table {self.table_number} · {self.capacity} seats'

class Booking(models.Model):
    customer=models.ForeignKey(Account,on_delete=models.PROTECT,related_name='bookings')
    table=models.ForeignKey(RestaurantTable,null=True,blank=True,on_delete=models.PROTECT,related_name='bookings')
    assigned_by=models.ForeignKey(Account,null=True,blank=True,on_delete=models.SET_NULL,related_name='assigned_bookings')
    start_at=models.DateTimeField()
    end_at=models.DateTimeField()
    guest_count=models.PositiveIntegerField(validators=[MinValueValidator(1)])
    booking_status=models.CharField(max_length=15,choices=[(x,x.title()) for x in ['PENDING','APPROVED','SEATED','COMPLETED','CANCELLED']],default='PENDING')
    created_at=models.DateTimeField(auto_now_add=True)
    def __str__(self): return f'Booking #{self.pk} · {self.guest_count} guests'
    def clean(self):
        from django.core.exceptions import ValidationError
        if self.start_at and self.end_at and self.end_at<=self.start_at: raise ValidationError('End must be after start.')
        if self.table_id and self.guest_count is not None and self.guest_count>self.table.capacity: raise ValidationError('Table capacity exceeded.')
        if self.booking_status in ['APPROVED','SEATED'] and not self.table_id: raise ValidationError('Assign a table first.')
        if self.table_id and self.start_at and self.end_at and self.booking_status in ['APPROVED','SEATED'] and Booking.objects.filter(table=self.table,booking_status__in=['APPROVED','SEATED'],start_at__lt=self.end_at,end_at__gt=self.start_at).exclude(pk=self.pk).exists(): raise ValidationError('This table already has an overlapping booking.')

class SystemSetting(models.Model):
    setting_key=models.CharField(max_length=50,unique=True)
    setting_value=models.CharField(max_length=250)
    updated_by=models.ForeignKey(Account,null=True,blank=True,on_delete=models.SET_NULL)
    updated_at=models.DateTimeField(auto_now=True)
    def __str__(self): return self.setting_key

class Order(models.Model):
    class Status(models.TextChoices):
        DRAFT='DRAFT','Cart'
        PENDING_PAYMENT='PENDING_PAYMENT','Awaiting payment'
        CONFIRMED='CONFIRMED','Confirmed'
        ACCEPTED='ACCEPTED','Accepted'
        PREPARING='PREPARING','Preparing'
        READY='READY','Ready'
        OUT_FOR_DELIVERY='OUT_FOR_DELIVERY','Out for delivery'
        COMPLETED='COMPLETED','Completed'
        CANCELLED='CANCELLED','Cancelled'
    order_number=models.CharField(max_length=24,unique=True,default=uuid.uuid4)
    customer=models.ForeignKey(Account,on_delete=models.PROTECT,related_name='orders')
    booking=models.ForeignKey(Booking,null=True,blank=True,on_delete=models.PROTECT)
    offer=models.ForeignKey(Offer,null=True,blank=True,on_delete=models.PROTECT)
    service_type=models.CharField(max_length=12,choices=[('DINE_IN','Dine-in'),('TAKEAWAY','Takeaway'),('DELIVERY','Delivery')],default='TAKEAWAY')
    order_status=models.CharField(max_length=20,choices=Status.choices,default=Status.DRAFT)
    subtotal=models.DecimalField(max_digits=10,decimal_places=2,default=0)
    discount_amount=models.DecimalField(max_digits=10,decimal_places=2,default=0)
    tax_amount=models.DecimalField(max_digits=10,decimal_places=2,default=0)
    delivery_fee=models.DecimalField(max_digits=10,decimal_places=2,default=0)
    total_amount=models.DecimalField(max_digits=10,decimal_places=2,default=0)
    pickup_at=models.DateTimeField(null=True,blank=True)
    placed_at=models.DateTimeField(null=True,blank=True)
    cancelled_at=models.DateTimeField(null=True,blank=True)
    cancel_reason=models.CharField(max_length=250,blank=True)
    note=models.CharField(max_length=250,blank=True)
    stock_consumed=models.BooleanField(default=False)
    class Meta:
        ordering=['-pk']
        constraints=[models.UniqueConstraint(fields=['customer'],condition=Q(order_status='DRAFT'),name='one_cart_per_customer')]
    def save(self,*args,**kwargs):
        if not self.pk and len(str(self.order_number))>24: self.order_number='CC-'+uuid.uuid4().hex[:10].upper()
        super().save(*args,**kwargs)
    def __str__(self): return self.order_number

class OrderItem(models.Model):
    order=models.ForeignKey(Order,on_delete=models.CASCADE,related_name='items')
    menu_item=models.ForeignKey(MenuItem,on_delete=models.PROTECT)
    item_name=models.CharField(max_length=120)
    quantity=models.PositiveIntegerField(validators=[MinValueValidator(1),MaxValueValidator(30)])
    unit_price=models.DecimalField(max_digits=9,decimal_places=2)
    line_total=models.DecimalField(max_digits=10,decimal_places=2)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['order','menu_item'],name='unique_order_item')]
    def save(self,*args,**kwargs):
        self.line_total=self.quantity*self.unit_price
        super().save(*args,**kwargs)
    def __str__(self): return f'{self.item_name} × {self.quantity}'

class OrderStatusHistory(models.Model):
    order=models.ForeignKey(Order,on_delete=models.CASCADE,related_name='history')
    changed_by=models.ForeignKey(Account,null=True,blank=True,on_delete=models.SET_NULL)
    previous_status=models.CharField(max_length=20,blank=True)
    new_status=models.CharField(max_length=20)
    note=models.CharField(max_length=250,blank=True)
    changed_at=models.DateTimeField(auto_now_add=True)

class Payment(models.Model):
    order=models.ForeignKey(Order,on_delete=models.PROTECT,related_name='payments')
    transaction_ref=models.CharField(max_length=70,unique=True)
    amount=models.DecimalField(max_digits=10,decimal_places=2)
    payment_method=models.CharField(max_length=10,default='UPI')
    payment_status=models.CharField(max_length=12,choices=[(x,x.title()) for x in ['PENDING','VERIFIED','REJECTED']],default='PENDING')
    attempted_at=models.DateTimeField(auto_now_add=True)
    paid_at=models.DateTimeField(null=True,blank=True)
    verified_by=models.ForeignKey(Account,null=True,blank=True,on_delete=models.SET_NULL)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['order'],condition=Q(payment_status='VERIFIED'),name='one_verified_payment'),models.UniqueConstraint(fields=['order'],condition=Q(payment_status='PENDING'),name='one_pending_payment')]

class Refund(models.Model):
    payment=models.OneToOneField(Payment,on_delete=models.PROTECT,related_name='refund')
    refund_ref=models.CharField(max_length=70,unique=True,null=True,blank=True)
    refund_amount=models.DecimalField(max_digits=10,decimal_places=2)
    reason=models.TextField()
    refund_status=models.CharField(max_length=12,choices=[(x,x.title()) for x in ['REQUESTED','PROCESSED','REJECTED']],default='REQUESTED')
    requested_at=models.DateTimeField(auto_now_add=True)
    processed_at=models.DateTimeField(null=True,blank=True)

class Delivery(models.Model):
    order=models.OneToOneField(Order,on_delete=models.PROTECT,related_name='delivery')
    rider=models.ForeignKey(StaffProfile,null=True,blank=True,on_delete=models.PROTECT)
    delivery_address=models.TextField()
    contact_phone=models.CharField(max_length=20)
    delivery_status=models.CharField(max_length=18,choices=[(x,x.replace('_',' ').title()) for x in ['UNASSIGNED','ASSIGNED','OUT_FOR_DELIVERY','DELIVERED']],default='UNASSIGNED')
    assigned_at=models.DateTimeField(null=True,blank=True)
    delivered_at=models.DateTimeField(null=True,blank=True)

class Feedback(models.Model):
    order=models.OneToOneField(Order,on_delete=models.PROTECT,related_name='feedback')
    customer=models.ForeignKey(Account,on_delete=models.PROTECT)
    rating=models.PositiveSmallIntegerField(validators=[MinValueValidator(1),MaxValueValidator(5)])
    review_text=models.TextField(max_length=1000)
    visibility_status=models.BooleanField(default=True)
    created_at=models.DateTimeField(auto_now_add=True)

class FeedbackResponse(models.Model):
    feedback=models.ForeignKey(Feedback,on_delete=models.CASCADE,related_name='responses')
    responder=models.ForeignKey(Account,on_delete=models.PROTECT)
    response_text=models.TextField(max_length=1000)
    responded_at=models.DateTimeField(auto_now_add=True)

class ContactMessage(models.Model):
    """Guest enquiries submitted through the public Contact page."""
    TOPICS = [
        ('GENERAL', 'General enquiry'),
        ('RESERVATION', 'Table reservation'),
        ('ORDER', 'Order or takeaway'),
        ('EVENT', 'Group dining or celebration'),
        ('FEEDBACK', 'Feedback'),
    ]
    full_name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    subject = models.CharField(max_length=20, choices=TOPICS)
    message = models.TextField(max_length=1500)
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.full_name} – {self.get_subject_display()}'
