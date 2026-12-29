from datetime import timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone
from restaurant.models import *
class Command(BaseCommand):
    help='Create sample menu, inventory, tables, offers, and local demo accounts. Never run in production.'
    def handle(self,*args,**kwargs):
        for email,name,role,job in [('admin@copper.local','Restaurant Admin','ADMIN',None),('staff@copper.local','Kitchen Staff','STAFF','Kitchen'),('rider@copper.local','Delivery Rider','STAFF','Rider'),('customer@copper.local','Demo Customer','CUSTOMER',None)]:
            u,created=Account.objects.get_or_create(username=email,defaults={'email':email,'first_name':name,'role':role,'is_staff':role=='ADMIN','is_superuser':role=='ADMIN'})
            if created:u.set_password('CopperDemo@2026');u.save()
            if job:StaffProfile.objects.get_or_create(account=u,defaults={'job_role':job})
        cats={}
        for cat in ['Starters','Main Course','Gujarati Specials','Rice & Breads','Beverages','Desserts']:
            cats[cat]=Category.objects.get_or_create(name=cat,defaults={'description':cat})[0]
        rows=[
        ('Paneer Tikka','Starters','Char-grilled paneer, peppers and aromatic spices.',229,0,True,True,['Paneer','Bell pepper','Spices']),
        ('Vegetable Spring Rolls','Starters','Crisp golden rolls with a colourful vegetable filling.',149,1,True,False,['Vegetables','Flour']),
        ('Khaman Dhokla','Gujarati Specials','Light and fluffy steamed gram flour bites, tempered with mustard.',119,2,False,False,['Gram flour','Spices']),
        ('Paneer Butter Masala','Main Course','Soft paneer in a velvety tomato, butter and cashew gravy.',289,3,True,False,['Paneer','Tomato','Butter']),
        ('Dal Makhani','Main Course','Slow-cooked black lentils finished with cream and spices.',219,4,False,False,['Lentils','Butter','Spices']),
        ('Gujarati Royal Thali','Gujarati Specials','A generous selection of Gujarati sabzi, dal, rice, breads and sweets.',349,5,True,False,['Vegetables','Lentils','Rice','Flour']),
        ('Vegetable Biryani','Rice & Breads','Fragrant basmati rice layered with garden vegetables and herbs.',249,6,True,True,['Rice','Vegetables','Spices']),
        ('Masala Dosa','Main Course','Golden rice crepe with spiced potato, chutney and sambar.',179,7,False,False,['Rice','Potato','Lentils']),
        ('Butter Naan','Rice & Breads','Soft tandoor-baked flatbread brushed with butter.',59,8,False,False,['Flour','Butter']),
        ('Mango Lassi','Beverages','Creamy chilled yogurt blended with sweet mango.',119,9,False,False,['Yogurt','Mango']),
        ('Gulab Jamun','Desserts','Two warm milk dumplings soaked in cardamom syrup.',99,10,False,False,['Milk','Sugar']),
        ('Brownie & Ice Cream','Desserts','Rich warm brownie with a scoop of vanilla ice cream.',189,11,False,False,['Chocolate','Milk','Flour']),
        ]
        for name,cat,desc,price,index,feat,spicy,ingredients in rows:
            item,_=MenuItem.objects.get_or_create(name=name,category=cats[cat],defaults=dict(description=desc,price=price,photo_index=index,featured=feat,spicy=spicy,prep_minutes=20))
            for name in ingredients:
                ing,_=Ingredient.objects.get_or_create(name=name,defaults={'stock_quantity':Decimal('30'),'unit':'kg','low_stock_threshold':2})
                Recipe.objects.get_or_create(menu_item=item,ingredient=ing,defaults={'quantity_required':Decimal('.100')})
        for n,cap in enumerate([2,2,4,4,4,6,6,8],1):
            RestaurantTable.objects.get_or_create(table_number=f'T{n:02}',defaults={'capacity':cap})
        Offer.objects.get_or_create(coupon_code='COURTYARD10',defaults={'name':'Enjoy 10% off your next meal','discount_type':'PERCENT','discount_value':10,'min_order_amount':500,'ends_at':timezone.now()+timedelta(days=365)})
        SystemSetting.objects.get_or_create(setting_key='tax_percent',defaults={'setting_value':'5'})
        SystemSetting.objects.get_or_create(setting_key='delivery_fee',defaults={'setting_value':'40'})
        self.stdout.write(self.style.SUCCESS('Sample data ready. Demo accounts share password CopperDemo@2026. Change or remove before deploying.'))
