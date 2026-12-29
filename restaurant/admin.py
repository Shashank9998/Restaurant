from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import *
@admin.register(Account)
class AccountAdmin(UserAdmin):
    fieldsets=UserAdmin.fieldsets+(('Restaurant',{'fields':('role','phone')}),)
    add_fieldsets=UserAdmin.add_fieldsets+(('Restaurant',{'fields':('email','role','phone')}),)
# Django's built-in superuser backend is available for maintenance only; use the
# custom panel for operational actions that enforce state-transition rules.
for model in [Category,MenuItem,Ingredient,Recipe,Offer,OfferItem,StaffProfile,Attendance,RestaurantTable,SystemSetting,ContactMessage]:
    admin.site.register(model)
for model in [Order,OrderItem,OrderStatusHistory,Booking,Payment,Refund,Delivery,Feedback,FeedbackResponse]:
    class ReadOnly(admin.ModelAdmin):
        def has_add_permission(self,request): return False
        def has_change_permission(self,request,obj=None): return False
        def has_delete_permission(self,request,obj=None): return False
    admin.site.register(model,ReadOnly)
