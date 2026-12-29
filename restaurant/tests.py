from datetime import timedelta
from decimal import Decimal
from django.test import TestCase,Client
from django.urls import reverse
from django.utils import timezone
from django.core.exceptions import ValidationError
from .models import *
from .services import advance,cart_for,totals

class RestaurantFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer=Account.objects.create_user(username='customer@test.local',email='customer@test.local',password='StrongDemo@123')
        cls.other=Account.objects.create_user(username='other@test.local',email='other@test.local',password='StrongDemo@123')
        cls.staff=Account.objects.create_user(username='staff@test.local',email='staff@test.local',password='StrongDemo@123',role='STAFF')
        StaffProfile.objects.create(account=cls.staff,job_role='Kitchen')
        cls.rider=Account.objects.create_user(username='rider@test.local',email='rider@test.local',password='StrongDemo@123',role='STAFF')
        cls.rider_profile=StaffProfile.objects.create(account=cls.rider,job_role='Rider')
        cls.admin=Account.objects.create_user(username='manager@test.local',email='manager@test.local',password='StrongDemo@123',role='ADMIN')
        cls.cat=Category.objects.create(name='Main')
        cls.item=MenuItem.objects.create(category=cls.cat,name='Paneer',description='Test paneer',price=Decimal('100'),featured=True)
        cls.ing=Ingredient.objects.create(name='Paneer',stock_quantity=Decimal('5'),unit='kg')
        Recipe.objects.create(menu_item=cls.item,ingredient=cls.ing,quantity_required=Decimal('.1'))
        cls.table=RestaurantTable.objects.create(table_number='T1',capacity=4)
    def setUp(self): self.client.force_login(self.customer)
    def place(self,service='TAKEAWAY',**kwargs):
        self.client.post(reverse('add_cart',args=[self.item.pk]),{'quantity':2})
        values={'service_type':service,'pickup_at':(timezone.localtime()+timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'),'note':'Test',**kwargs}
        res=self.client.post(reverse('checkout'),values)
        self.assertEqual(res.status_code,302,res.content[:300])
        return Order.objects.get(customer=self.customer,order_status='PENDING_PAYMENT')
    def verify(self,order):
        self.client.post(reverse('payment',args=[order.pk]),{'reference':'TEST12345678'})
        p=order.payments.get(); self.client.force_login(self.admin)
        self.client.post(reverse('verify_payment',args=[p.pk]),{'action':'verify','bank_checked':'yes'})
        order.refresh_from_db(); self.assertEqual(order.order_status,'CONFIRMED')
        return p
    def test_public_pages(self):
        self.client.logout()
        for url in ['/','/menu/','/about/','/register/','/login/']:
            self.assertEqual(self.client.get(url).status_code,200,url)
    def test_register_customer(self):
        self.client.logout()
        r=self.client.post('/register/',{'first_name':'New User','email':'new@test.local','phone':'9999999999','password1':'A-strong-demo@789','password2':'A-strong-demo@789','role':'ADMIN'})
        self.assertEqual(r.status_code,302)
        self.assertEqual(Account.objects.get(email='new@test.local').role,'CUSTOMER')
    def test_cart_update_and_price_snapshot(self):
        self.client.post(reverse('add_cart',args=[self.item.pk]),{'quantity':2})
        line=cart_for(self.customer).items.get()
        self.client.post(reverse('cart_update',args=[line.pk]),{'quantity':3})
        line.refresh_from_db(); self.assertEqual(line.line_total,Decimal('300'))
        self.assertEqual(self.client.get('/cart/').status_code,200)
        self.item.price=Decimal('120');self.item.save()
        self.assertEqual(totals(cart_for(self.customer))['subtotal'],Decimal('360'))
    def test_payment_and_kitchen_completion(self):
        o=self.place()
        self.assertEqual(o.total_amount,Decimal('210.00'))
        self.assertEqual(self.client.get(reverse('qr',args=[o.pk])).headers['Content-Type'],'image/png')
        self.assertEqual(self.client.get(reverse('payment',args=[o.pk])).status_code,200)
        self.verify(o)
        self.client.force_login(self.staff)
        for status in ['ACCEPTED','PREPARING','READY','COMPLETED']:
            r=self.client.post(reverse('advance_order',args=[o.pk]),{'status':status})
            self.assertEqual(r.status_code,302)
            o.refresh_from_db();self.assertEqual(o.order_status,status)
        self.ing.refresh_from_db();self.assertEqual(self.ing.stock_quantity,Decimal('4.8'))
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse('bill',args=[o.pk])).status_code,200)
        self.assertEqual(self.client.get(reverse('order_detail',args=[o.pk])).status_code,200)
        self.client.post(reverse('review',args=[o.pk]),{'rating':5,'review_text':'Excellent'})
        self.assertTrue(Feedback.objects.filter(order=o).exists())
    def test_reject_retry_and_no_auto_confirm(self):
        o=self.place()
        self.client.post(reverse('payment',args=[o.pk]),{'reference':'BAD123456'})
        p=o.payments.get();o.refresh_from_db();self.assertEqual(o.order_status,'PENDING_PAYMENT')
        self.client.force_login(self.admin)
        self.client.post(reverse('verify_payment',args=[p.pk]),{'action':'verify'})
        p.refresh_from_db();self.assertEqual(p.payment_status,'PENDING')
        self.client.post(reverse('verify_payment',args=[p.pk]),{'action':'reject'})
        self.client.force_login(self.customer)
        self.client.post(reverse('payment',args=[o.pk]),{'reference':'RETRY123456'})
        self.assertEqual(o.payments.count(),2)
    def test_authorization_and_cross_customer(self):
        o=self.place()
        self.assertEqual(self.client.get('/panel/').status_code,403)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('order_detail',args=[o.pk])).status_code,404)
        self.assertEqual(self.client.get(reverse('qr',args=[o.pk])).status_code,404)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get('/panel/payments/').status_code,403)
        self.assertEqual(self.client.get('/panel/catalog/menu/').status_code,403)
    def test_cancellation_refund(self):
        o=self.place();self.verify(o);self.client.force_login(self.customer)
        self.client.post(reverse('cancel_order',args=[o.pk]),{'reason':'Changed plans'})
        o.refresh_from_db();self.assertEqual(o.order_status,'CANCELLED')
        r=Refund.objects.get(payment__order=o)
        self.client.force_login(self.admin)
        self.client.post(reverse('process_refund',args=[r.pk]),{'action':'process','reference':'REFUND123456','bank_checked':'yes'})
        r.refresh_from_db();self.assertEqual(r.refund_status,'PROCESSED')
    def test_delivery_workflow(self):
        o=self.place('DELIVERY',delivery_address='Test address',contact_phone='1234567890')
        self.assertEqual(o.delivery_fee,Decimal('40.00'));self.verify(o)
        self.client.force_login(self.staff)
        self.client.post(reverse('assign_rider',args=[o.delivery.pk]),{'rider':self.rider_profile.pk})
        for status in ['ACCEPTED','PREPARING','READY','OUT_FOR_DELIVERY','COMPLETED']:
            self.client.post(reverse('advance_order',args=[o.pk]),{'status':status})
        o.refresh_from_db();self.assertEqual(o.order_status,'COMPLETED')
        self.assertEqual(Delivery.objects.get(order=o).delivery_status,'DELIVERED')
    def test_book_table_and_overlap(self):
        start=timezone.now()+timedelta(hours=4);end=start+timedelta(hours=1)
        b=Booking.objects.create(customer=self.customer,start_at=start,end_at=end,guest_count=2)
        self.client.force_login(self.staff)
        self.client.post(reverse('update_booking',args=[b.pk]),{'status':'APPROVED','table':self.table.pk})
        b.refresh_from_db();self.assertEqual(b.booking_status,'APPROVED')
        b2=Booking(customer=self.other,start_at=start,end_at=end,guest_count=2,table=self.table,booking_status='APPROVED')
        with self.assertRaises(ValidationError):b2.full_clean()
        self.client.force_login(self.customer)
        o=self.place('DINE_IN',booking=b.pk)
        self.assertEqual(o.booking,b)
    def test_panel_routes(self):
        self.client.force_login(self.admin)
        for url in ['/panel/','/panel/orders/','/panel/bookings/','/panel/delivery/','/panel/feedback/','/panel/attendance/','/panel/people/','/panel/payments/','/panel/reports/','/panel/reports/orders.csv','/panel/catalog/menu/','/panel/catalog/menu/add/','/panel/catalog/settings/','/panel/catalog/offers/']:
            self.assertEqual(self.client.get(url).status_code,200,url)
    def test_coupon(self):
        Offer.objects.create(name='Ten percent',coupon_code='TEN',discount_type='PERCENT',discount_value=10,min_order_amount=100,ends_at=timezone.now()+timedelta(days=1))
        o=self.place(coupon='TEN')
        self.assertEqual(o.discount_amount,Decimal('20.00'))
        self.assertEqual(o.total_amount,Decimal('189.00'))
    def test_unavailable_item_cannot_checkout(self):
        self.client.post(reverse('add_cart',args=[self.item.pk]),{'quantity':1})
        self.item.is_available=False;self.item.save()
        r=self.client.post('/checkout/',{'service_type':'TAKEAWAY','pickup_at':(timezone.localtime()+timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M')})
        self.assertEqual(r.status_code,200)
        self.assertFalse(Order.objects.filter(order_status='PENDING_PAYMENT').exists())

class ReservationAvailabilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer=Account.objects.create_user(username='guest@test.local',email='guest@test.local')
        cls.other=Account.objects.create_user(username='another@test.local',email='another@test.local')
        cls.staff=Account.objects.create_user(username='team@test.local',email='team@test.local',role='STAFF')
        StaffProfile.objects.create(account=cls.staff,job_role='Service')
        cls.table=RestaurantTable.objects.create(table_number='T1',capacity=4)
        cls.small=RestaurantTable.objects.create(table_number='T2',capacity=2)

    def setUp(self):
        self.start=timezone.localtime().replace(second=0,microsecond=0)+timedelta(hours=3)
        self.end=self.start+timedelta(hours=1)
        self.client.force_login(self.customer)

    def booking(self, status='APPROVED', customer=None, start=None, end=None, table=None):
        return Booking.objects.create(
            customer=customer or self.other, table=table or self.table,
            start_at=start or self.start,end_at=end or self.end,
            guest_count=3,booking_status=status,
        )

    def slot_data(self,start=None,end=None,guests=3):
        return {
            'start_at':(start or self.start).strftime('%Y-%m-%dT%H:%M'),
            'end_at':(end or self.end).strftime('%Y-%m-%dT%H:%M'),
            'guest_count':guests,
        }

    def check(self,start=None,end=None,guests=3):
        return self.client.get(reverse('bookings'),self.slot_data(start,end,guests))

    def get_card(self,response,table):
        return next(c for c in response.context['cards'] if c['table'].pk==table.pk)

    def test_customer_slot_cards_reserved_and_capacity(self):
        self.booking()
        response=self.check()
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.get_card(response,self.table)['status'],'RESERVED')
        self.assertEqual(self.get_card(response,self.small)['status'],'TOO_SMALL')
        self.assertEqual(response.context['available_count'],0)
        self.assertContains(response,'No suitable tables for this time')
        self.assertNotContains(response,self.other.email)

    def test_non_overlapping_slot_exact_boundary_bookable(self):
        self.booking()
        before=self.check(self.start-timedelta(hours=1),self.start)
        after=self.check(self.end,self.end+timedelta(hours=1))
        partial=self.check(self.end-timedelta(minutes=15),self.end+timedelta(hours=1))
        self.assertEqual(self.get_card(before,self.table)['status'],'AVAILABLE')
        self.assertEqual(self.get_card(after,self.table)['status'],'AVAILABLE')
        self.assertEqual(self.get_card(partial,self.table)['status'],'RESERVED')

    def test_preferred_table_request_pending_then_approved(self):
        response=self.client.post(reverse('bookings'),{**self.slot_data(),'table':self.table.pk})
        self.assertEqual(response.status_code,302)
        b=Booking.objects.get(customer=self.customer)
        self.assertEqual(b.booking_status,'PENDING')
        self.assertEqual(b.table,self.table)
        self.assertEqual(self.get_card(self.check(),self.table)['status'],'AVAILABLE')
        self.client.force_login(self.staff)
        self.client.post(reverse('update_booking',args=[b.pk]),{'status':'APPROVED','table':self.table.pk})
        b.refresh_from_db()
        self.assertEqual(b.booking_status,'APPROVED')
        self.client.force_login(self.customer)
        self.assertEqual(self.get_card(self.check(),self.table)['status'],'RESERVED')

    def test_stale_or_undersized_table_submission_rejected(self):
        self.booking()
        for pk in (self.table.pk,self.small.pk,999999,'invalid'):
            response=self.client.post(reverse('bookings'),{**self.slot_data(),'table':pk})
            self.assertEqual(response.status_code,200)
        self.assertFalse(Booking.objects.filter(customer=self.customer).exists())

    def test_staff_filtered_choices_and_overlap_rejected(self):
        approved=self.booking()
        pending=self.booking(status='PENDING',customer=self.customer)
        self.client.force_login(self.staff)
        response=self.client.get(reverse('panel_bookings'),self.slot_data())
        self.assertEqual(self.get_card(response,self.table)['status'],'RESERVED')
        self.assertEqual(response.context['counts']['reserved'],1)
        row=next(r for r in response.context['rows'] if r['booking']==pending)
        self.assertEqual(row['choices'],[])
        self.client.post(reverse('update_booking',args=[pending.pk]),{'status':'APPROVED','table':self.table.pk})
        pending.refresh_from_db()
        self.assertEqual(pending.booking_status,'PENDING')
        approved.refresh_from_db()
        self.assertEqual(approved.booking_status,'APPROVED')

    def test_staff_dashboard_shows_future_reservation_even_outside_filter(self):
        b=self.booking()
        self.client.force_login(self.staff)
        response=self.client.get(reverse('panel_bookings'))
        card=self.get_card(response,self.table)
        self.assertEqual(card['status'],'AVAILABLE')
        self.assertEqual(card['next_booking'],b)
        self.assertContains(response,'Reserved next')

    def test_cancellation_releases_selected_slot(self):
        b=self.booking(customer=self.customer)
        self.assertEqual(self.get_card(self.check(),self.table)['status'],'RESERVED')
        self.client.post(reverse('cancel_booking',args=[b.pk]))
        b.refresh_from_db()
        self.assertEqual(b.booking_status,'CANCELLED')
        self.assertEqual(self.get_card(self.check(),self.table)['status'],'AVAILABLE')

    def test_seat_only_within_approved_time_and_then_clean(self):
        future=self.booking()
        self.client.force_login(self.staff)
        self.client.post(reverse('update_booking',args=[future.pk]),{'status':'SEATED'})
        future.refresh_from_db()
        self.assertEqual(future.booking_status,'APPROVED')
        now=timezone.localtime()
        b=self.booking(start=now-timedelta(minutes=10),end=now+timedelta(minutes=45))
        self.client.post(reverse('update_booking',args=[b.pk]),{'status':'SEATED'})
        b.refresh_from_db(); self.table.refresh_from_db()
        self.assertEqual(b.booking_status,'SEATED')
        self.assertEqual(self.table.table_status,'OCCUPIED')
        response=self.client.get(reverse('panel_bookings'))
        self.assertEqual(self.get_card(response,self.table)['status'],'OCCUPIED')
        self.client.post(reverse('update_booking',args=[b.pk]),{'status':'COMPLETED'})
        self.table.refresh_from_db()
        self.assertEqual(self.table.table_status,'CLEANING')
        response=self.client.get(reverse('panel_bookings'))
        self.assertEqual(self.get_card(response,self.table)['status'],'CLEANING')
        self.client.post(reverse('table_clean',args=[self.table.pk]))
        self.table.refresh_from_db()
        self.assertEqual(self.table.table_status,'AVAILABLE')
        # Cleaning the physical table does not remove a confirmed future slot.
        response=self.client.get(reverse('panel_bookings'),self.slot_data())
        self.assertEqual(self.get_card(response,self.table)['status'],'RESERVED')

    def test_invalid_slot_and_permissions(self):
        bad=self.check(self.end,self.start)
        self.assertEqual(bad.status_code,200)
        self.assertIsNone(bad.context['slot'])
        self.assertFalse(Booking.objects.exists())
        b=self.booking()
        self.assertEqual(self.client.post(reverse('cancel_booking',args=[b.pk])).status_code,404)
        self.assertEqual(self.client.post(reverse('update_booking',args=[b.pk]),{'status':'CANCELLED'}).status_code,403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('bookings')).status_code,403)

class ContactPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Account.objects.create_user(username='contactadmin@test.local', email='contactadmin@test.local', password='LocalTest@123', role='ADMIN')
        cls.staff = Account.objects.create_user(username='contactstaff@test.local', email='contactstaff@test.local', password='LocalTest@123', role='STAFF')
        StaffProfile.objects.create(account=cls.staff,job_role='Kitchen')
        cls.customer = Account.objects.create_user(username='contactcustomer@test.local', email='contactcustomer@test.local', password='LocalTest@123')

    def test_public_contact_form(self):
        self.assertEqual(self.client.get(reverse('contact')).status_code, 200)
        payload = {'full_name':'Test Guest','email':'guest@example.test','phone':'','subject':'RESERVATION','message':'A test enquiry about a future booking.'}
        self.assertRedirects(self.client.post(reverse('contact'), payload), reverse('contact'))
        self.assertEqual(ContactMessage.objects.get().subject, 'RESERVATION')
        self.assertFalse(ContactMessage.objects.get().is_read)
        self.assertEqual(self.client.post(reverse('contact'), {**payload, 'email':'invalid', 'message':'a'}).status_code, 200)
        self.assertEqual(ContactMessage.objects.count(), 1)

    def test_contact_inbox_authorization(self):
        entry = ContactMessage.objects.create(full_name='Guest',email='guest@example.test',subject='GENERAL',message='A test enquiry.')
        for account in (self.staff,self.customer):
            self.client.force_login(account)
            self.assertEqual(self.client.get(reverse('panel_contacts')).status_code,403)
            self.assertEqual(self.client.post(reverse('mark_contact_read',args=[entry.pk])).status_code,403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('panel_contacts')), 'A test enquiry.')
        self.assertEqual(self.client.get(reverse('mark_contact_read',args=[entry.pk])).status_code,405)
        self.assertRedirects(self.client.post(reverse('mark_contact_read',args=[entry.pk])),reverse('panel_contacts'))
        entry.refresh_from_db()
        self.assertTrue(entry.is_read)

class PanelPolishTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin=Account.objects.create_user(username='admin@panel.test',email='admin@panel.test',role='ADMIN',password='Demo12345!')
        cls.staff=Account.objects.create_user(username='staff@panel.test',email='staff@panel.test',role='STAFF',password='Demo12345!')
        StaffProfile.objects.create(account=cls.staff,job_role='Kitchen')
        cls.category=Category.objects.create(name='Mains')
        cls.other=Category.objects.create(name='Desserts')
        cls.dish=MenuItem.objects.create(category=cls.category,name='Paneer Test',price=Decimal('120'),featured=True)
        MenuItem.objects.create(category=cls.other,name='Kulfi',price=Decimal('60'),is_available=False)
        for n in range(13):
            MenuItem.objects.create(category=cls.category,name=f'Dish {n:02}',price=Decimal('99'))

    def test_public_scroll_top_on_every_public_base_page(self):
        for name in ('home','menu','about','contact','login','register'):
            with self.subTest(name=name):
                r=self.client.get(reverse(name))
                self.assertContains(r,'aria-label="Scroll to top"')
                self.assertContains(r,'href="#page-top"')
                self.assertContains(r,'scroll_top.js')

    def test_admin_pages_have_shared_theme_and_scroll_top(self):
        self.client.force_login(self.admin)
        for name in ('panel','panel_orders','panel_payments','panel_bookings','panel_delivery',
                     'panel_feedback','panel_attendance','panel_people','panel_contacts','reports'):
            with self.subTest(name=name):
                r=self.client.get(reverse(name))
                self.assertContains(r,'aria-label="Scroll to top"')
                self.assertContains(r,'panel_pro.css')
        for catalog in ('menu','categories','ingredients','recipes','offers','combo-items','tables','staff-profiles','settings'):
            self.assertContains(self.client.get(reverse('catalog',args=[catalog])),'panel_pro.js')

    def test_catalog_search_filter_and_pagination(self):
        self.client.force_login(self.admin)
        url=reverse('catalog',args=['menu'])
        r=self.client.get(url)
        self.assertEqual(len(r.context['rows']),12)
        self.assertEqual(r.context['page'].paginator.count,15)
        self.assertContains(r,'role="switch"')
        self.assertNotContains(r,'Toggle availability')
        self.assertContains(r,'Featured')
        self.assertEqual(len(self.client.get(url,{'page':2}).context['rows']),3)
        search=self.client.get(url,{'q':'Paneer','category':self.category.pk,'state':'active'})
        self.assertEqual(search.context['page'].paginator.count,1)
        self.assertContains(search,'Paneer Test')
        inactive=self.client.get(url,{'state':'inactive'})
        self.assertEqual(inactive.context['page'].paginator.count,1)
        self.assertContains(inactive,'Kulfi')

    def test_switch_saves_idempotent_state_and_rejects_bad_input(self):
        self.client.force_login(self.admin)
        url=reverse('catalog_remove',args=['menu',self.dish.pk])
        for _ in range(2):
            r=self.client.post(url,{'enabled':'0'},HTTP_ACCEPT='application/json')
            self.assertEqual(r.status_code,200)
            self.assertFalse(r.json()['enabled'])
            self.assertEqual(r.json()['stats']['inactive'],2)
        self.dish.refresh_from_db(); self.assertFalse(self.dish.is_available)
        self.assertEqual(self.client.post(url,{'enabled':'bad'}).status_code,400)
        self.assertEqual(self.client.get(url).status_code,405)
        self.assertEqual(self.client.post(url,{'enabled':'1'}).status_code,302)
        self.dish.refresh_from_db(); self.assertTrue(self.dish.is_available)

    def test_staff_has_polished_panel_but_cannot_modify_menu(self):
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse('panel')),'Staff workspace')
        self.assertContains(self.client.get(reverse('catalog',args=['ingredients'])),'aria-label="Scroll to top"')
        self.assertEqual(self.client.get(reverse('catalog',args=['menu'])).status_code,403)
        self.assertEqual(self.client.post(reverse('catalog_remove',args=['menu',self.dish.pk]),{'enabled':'0'}).status_code,403)
        self.dish.refresh_from_db();self.assertTrue(self.dish.is_available)
