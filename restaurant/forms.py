from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone
from .models import Account,Booking,Feedback,StaffProfile,ContactMessage
class RegisterForm(UserCreationForm):
    email=forms.EmailField(max_length=150)
    first_name=forms.CharField(label='Full name',max_length=100)
    phone=forms.CharField(max_length=20)
    class Meta:
        model=Account
        fields=['first_name','email','phone','password1','password2']
    def clean_email(self):
        email=self.cleaned_data['email'].strip().lower()
        if Account.objects.filter(email__iexact=email).exists(): raise forms.ValidationError('Email is already registered.')
        return email
    def save(self,commit=True):
        u=super().save(False)
        u.username=self.cleaned_data['email']
        u.role='CUSTOMER'
        if commit:u.save()
        return u

class ProfileForm(forms.ModelForm):
    class Meta:
        model=Account
        fields=['first_name','last_name','email','phone','date_of_birth','address_line_1','address_line_2','city','state','postal_code']
        labels={'first_name':'First name','last_name':'Last name','email':'Email address','phone':'Phone number','date_of_birth':'Date of birth','address_line_1':'Address line 1','address_line_2':'Address line 2','postal_code':'PIN code'}
        widgets={
            'first_name':forms.TextInput(attrs={'autocomplete':'given-name','placeholder':'Your first name'}),
            'last_name':forms.TextInput(attrs={'autocomplete':'family-name','placeholder':'Your last name'}),
            'email':forms.EmailInput(attrs={'autocomplete':'email','placeholder':'you@example.com'}),
            'phone':forms.TelInput(attrs={'autocomplete':'tel','placeholder':'10-digit phone number'}),
            'date_of_birth':forms.DateInput(attrs={'type':'date','autocomplete':'bday'}),
            'address_line_1':forms.TextInput(attrs={'autocomplete':'address-line1','placeholder':'House / flat, street'}),
            'address_line_2':forms.TextInput(attrs={'autocomplete':'address-line2','placeholder':'Area, landmark (optional)'}),
            'city':forms.TextInput(attrs={'autocomplete':'address-level2','placeholder':'City'}),
            'state':forms.TextInput(attrs={'autocomplete':'address-level1','placeholder':'State'}),
            'postal_code':forms.TextInput(attrs={'autocomplete':'postal-code','inputmode':'numeric','placeholder':'PIN code'}),
        }
    def clean_email(self):
        email=self.cleaned_data['email'].strip().lower()
        if Account.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('This email address is already used by another account.')
        return email
    def save(self,commit=True):
        account=super().save(commit=False)
        account.username=account.email
        if commit: account.save()
        return account

class BasicProfileForm(ProfileForm):
    class Meta(ProfileForm.Meta):
        fields=['first_name','last_name','email','phone']
class BookingForm(forms.ModelForm):
    class Meta:
        model=Booking
        fields=['start_at','end_at','guest_count']
        widgets={'start_at':forms.DateTimeInput(format='%Y-%m-%dT%H:%M',attrs={'type':'datetime-local'}),'end_at':forms.DateTimeInput(format='%Y-%m-%dT%H:%M',attrs={'type':'datetime-local'})}
    def clean(self):
        d=super().clean()
        if d.get('start_at') and d['start_at']<timezone.now(): self.add_error('start_at','Choose a future time.')
        if d.get('guest_count',0)>20: self.add_error('guest_count','For groups above 20, contact the restaurant.')
        if d.get('start_at') and d.get('end_at') and d['end_at']<=d['start_at']:
            self.add_error('end_at','End must be after start.')
        return d

class ReservationWindowForm(forms.Form):
    start_at=forms.DateTimeField(label='Slot start',widget=forms.DateTimeInput(format='%Y-%m-%dT%H:%M',attrs={'type':'datetime-local'}))
    end_at=forms.DateTimeField(label='Slot end',widget=forms.DateTimeInput(format='%Y-%m-%dT%H:%M',attrs={'type':'datetime-local'}))
    def clean(self):
        d=super().clean()
        if d.get('start_at') and d.get('end_at') and d['end_at']<=d['start_at']:
            self.add_error('end_at','End must be after start.')
        return d

class CheckoutForm(forms.Form):
    service_type=forms.ChoiceField(choices=[('DINE_IN','Dine-in'),('TAKEAWAY','Takeaway'),('DELIVERY','Delivery')])
    booking=forms.ModelChoiceField(queryset=Booking.objects.none(),required=False)
    pickup_at=forms.DateTimeField(required=False,widget=forms.DateTimeInput(attrs={'type':'datetime-local'}))
    delivery_address=forms.CharField(required=False,widget=forms.Textarea(attrs={'rows':3}),max_length=500)
    contact_phone=forms.CharField(required=False,max_length=20)
    coupon=forms.CharField(required=False,max_length=30)
    note=forms.CharField(required=False,max_length=250)
    def __init__(self,*args,user,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['booking'].queryset=Booking.objects.filter(customer=user,booking_status='APPROVED',end_at__gt=timezone.now())
    def clean(self):
        d=super().clean(); typ=d.get('service_type')
        if typ=='DINE_IN' and not d.get('booking'): self.add_error('booking','Select an approved booking or book a table first.')
        if typ=='TAKEAWAY' and (not d.get('pickup_at') or d['pickup_at']<timezone.now()): self.add_error('pickup_at','Please choose a future pickup time.')
        if typ=='DELIVERY':
            if not d.get('delivery_address'): self.add_error('delivery_address','Enter delivery address.')
            if not d.get('contact_phone'): self.add_error('contact_phone','Enter a contact number.')
        return d
class FeedbackForm(forms.ModelForm):
    class Meta:
        model=Feedback
        fields=['rating','review_text']
        widgets={'rating':forms.Select(choices=[(i,f'{i} star'+('s' if i!=1 else '')) for i in range(5,0,-1)]),'review_text':forms.Textarea(attrs={'rows':3})}
class StaffCreateForm(UserCreationForm):
    email=forms.EmailField(max_length=150)
    first_name=forms.CharField(label='Full name',max_length=100)
    phone=forms.CharField(max_length=20,required=False)
    job_role=forms.ChoiceField(choices=StaffProfile._meta.get_field('job_role').choices)
    class Meta:
        model=Account
        fields=['first_name','email','phone','job_role','password1','password2']
    def clean_email(self):
        email=self.cleaned_data['email'].lower()
        if Account.objects.filter(email__iexact=email).exists(): raise forms.ValidationError('Email already used.')
        return email
    def save(self,commit=True):
        u=super().save(False); u.username=u.email; u.role='STAFF'; u.save()
        StaffProfile.objects.create(account=u,job_role=self.cleaned_data['job_role'])
        return u

class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ['full_name', 'email', 'phone', 'subject', 'message']
        labels = {'full_name': 'Full name', 'email': 'Email address', 'phone': 'Phone (optional)', 'subject': 'How can we help?', 'message': 'Your message'}
        widgets = {
            'full_name': forms.TextInput(attrs={'autocomplete': 'name', 'placeholder': 'Your name'}),
            'email': forms.EmailInput(attrs={'autocomplete': 'email', 'placeholder': 'you@example.com'}),
            'phone': forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'tel', 'placeholder': 'Phone number'}),
            'message': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Tell us how we can help…'}),
        }

    def clean_message(self):
        message = self.cleaned_data['message'].strip()
        if len(message) < 5:
            raise forms.ValidationError('Please enter a message of at least 5 characters.')
        return message
