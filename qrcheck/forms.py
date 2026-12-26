from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from qrcheck.models import UserProfile, Department


class SignUpForm(UserCreationForm):

    phone = forms.CharField(
        label="เบอร์โทร / call number",
        max_length=150,
        required=True,
        help_text='Required.'
    )

    department = forms.ModelChoiceField(
        queryset=Department.objects.filter(is_active=True).order_by('name'),
        label="หน่วยงาน ฝ่าย แผนก / department",
        required=True,
        help_text='Required.',
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    telegram_chat_id = forms.CharField(
        label="เลขที่ส่ง / telegram_chat_id",
        max_length=50,
        required=True,
        help_text='Required.'
    )

    class Meta:
        model = User
        fields = (
            'username', 'first_name', 'last_name', 'phone',
            'department', 'telegram_chat_id',
            'password1', 'password2'
        )

    def __init__(self, *args, **kwargs):
        super(SignUpForm, self).__init__(*args, **kwargs)
        for fieldname in [
            'username', 'first_name', 'last_name', 'phone',
            'department', 'telegram_chat_id',
            'password1', 'password2'
        ]:
            self.fields[fieldname].widget.attrs.update({'class': 'form-control'})