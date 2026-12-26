# forms.py
from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm

from qrcheck.models import UserProfile, Student, Schedule, Enrollment, Subject
from django.core.exceptions import ValidationError
from qrcheck.models import ClassSession, AttendanceLog
from django.core.validators import MinValueValidator, MaxValueValidator
import datetime

class StaffClassSessionForm(forms.ModelForm):
    
    class Meta:
        model = ClassSession
        fields = [
            'subject',
            'classroom',
            'date',
            'start_time',
            'end_time',
            'semester',
            'year',
        ]

        widgets = {
            'subject': forms.Select(attrs={
                'class': 'form-select'
            }),
            'classroom': forms.Select(attrs={
                'class': 'form-select'
            }),
            'semester': forms.Select(attrs={
                'class': 'form-select'
            }),
            'year': forms.Select(attrs={
                'class': 'form-select'
            }), 
            'date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date'
            }),
            'start_time': forms.TimeInput(attrs={
                'class': 'form-control',
                'type': 'time'
            }),
            'end_time': forms.TimeInput(attrs={
                'class': 'form-control',
                'type': 'time'
            }),
        }

    def clean(self):

        cleaned_data = super().clean()

        if (
            cleaned_data.get('start_time')
            and cleaned_data.get('end_time')
            and cleaned_data['end_time'] <= cleaned_data['start_time']
        ):
            self.add_error(
                'end_time',
                'End time must be later than start time.'
            )

        # ป้องกันเปลี่ยนข้อมูลหลักของ Session
        # เมื่อมีนักศึกษา Check-in แล้ว
        if self.instance and self.instance.pk:

            has_attendance = AttendanceLog.objects.filter(
                class_session=self.instance
            ).exists()

            if has_attendance:

                protected_fields = [
                    'subject',
                    'semester',
                    'year',
                ]

                for field in protected_fields:

                    old_value = getattr(self.instance, field)
                    new_value = cleaned_data.get(field)

                    if old_value != new_value:
                        self.add_error(
                            field,
                            'Cannot change this field because '
                            'attendance records already exist.'
                        )

        return cleaned_data
        
class SubjectForm(forms.ModelForm):

    class Meta:
        model = Subject
        fields = ['code', 'name', 'teacher']

        widgets = {
            'code': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'เช่น CS101'
            }),
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'ชื่อรายวิชา'
            }),
            'teacher': forms.Select(attrs={
                'class': 'form-select'
            }),
        }

        labels = {
            'code': 'รหัสวิชา',
            'name': 'ชื่อรายวิชา',
            'teacher': 'ครูผู้สอน',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['teacher'].required = False
        self.fields['teacher'].empty_label = '-- เลือกครูผู้สอน --'

        self.fields['teacher'].queryset = (
            UserProfile.objects
            .filter(role='teacher')
            .select_related('user')
            .order_by('user__first_name', 'user__username')
        )

class EmployeeCreateForm(UserCreationForm):
    class Meta:
        model = User
        fields = [
            'username',
            'first_name',
            'last_name',
            'email',
        ]
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'


class EmployeeEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
        }


class EmployeeProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = [
            'phone',
            'role',
            'department',
            'telegram_chat_id',
        ]
        widgets = {
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'role': forms.Select(attrs={'class': 'form-select'}),
            'department': forms.Select(attrs={'class': 'form-select'}),
            'telegram_chat_id': forms.TextInput(attrs={'class': 'form-control'}),
        }

class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            'student_id',
            'full_name',
            'email',
            'department',
        ]

        labels = {
            'student_id': 'รหัสนักศึกษา',
            'full_name': 'ชื่อ-นามสกุล',
            'email': 'อีเมล',
            'department': 'แผนก',
        }

        widgets = {
            'student_id': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'กรอกรหัสนักศึกษา',
            }),
            'full_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'กรอกชื่อ-นามสกุล',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'example@email.com',
            }),
            'department': forms.Select(attrs={
                'class': 'form-select',
            }),
        }

class EnrollmentForm(forms.ModelForm):
   
    class Meta:
        model = Enrollment
        fields = [
            'student',
            'subject',
            'semester',
            'year',
        ]

        labels = {
            'student': 'นักศึกษา',
            'subject': 'รายวิชา',
        }

        widgets = {
            'student': forms.Select(attrs={
                'class': 'form-select',
            }),
            'subject': forms.Select(attrs={
                'class': 'form-select',
            }),
            'semester': forms.Select(attrs={
                'class': 'form-select'
            }),
            'year': forms.Select(attrs={
                'class': 'form-select'
            }),
        }

    def clean(self):
        cleaned_data = super().clean()

        student = cleaned_data.get('student')
        subject = cleaned_data.get('subject')
        semester = cleaned_data.get('semester')
        year = cleaned_data.get('year')

        # ป้องกันการลงทะเบียนซ้ำในวิชา ภาคเรียน และปีเดียวกัน
        if student and subject and semester and year:
            duplicate = Enrollment.objects.filter(
                student=student,
                subject=subject,
                semester=semester,
                year=year,
            )

            # กรณีแก้ไข ไม่ตรวจพบรายการของตัวเอง
            if self.instance and self.instance.pk:
                duplicate = duplicate.exclude(pk=self.instance.pk)

            if duplicate.exists():
                raise forms.ValidationError(
                    'นักศึกษาคนนี้ลงทะเบียนรายวิชานี้ '
                    'ในภาคเรียนและปีการศึกษานี้แล้ว'
                )

        return cleaned_data


class ScheduleForm(forms.ModelForm):

    class Meta:
        model = Schedule
        fields = [
            'subject',
            'teacher',
            'classroom',
            'weekday',
            'start_time',
            'end_time',
            'semester',
            'year',
        ]

        labels = {
            'subject': 'รายวิชา',
            'teacher': 'อาจารย์ผู้สอน',
            'classroom': 'ห้องเรียน',
            'weekday': 'วันเรียน',
            'start_time': 'เวลาเริ่มเรียน',
            'end_time': 'เวลาสิ้นสุด',
        }

        widgets = {
            'subject': forms.Select(attrs={'class': 'form-select'}),
            'teacher': forms.Select(attrs={'class': 'form-select'}),
            'classroom': forms.Select(attrs={'class': 'form-select'}),
            'semester': forms.Select(attrs={'class': 'form-select'}),
            'year': forms.Select(attrs={'class': 'form-select'}),
            'weekday': forms.Select(attrs={'class': 'form-select'}),
            'start_time': forms.TimeInput(
                attrs={'class': 'form-control', 'type': 'time'},
                format='%H:%M'
            ),
            'end_time': forms.TimeInput(
                attrs={'class': 'form-control', 'type': 'time'},
                format='%H:%M'
            ),
        }

    def clean(self):
        cleaned_data = super().clean()

        start_time = cleaned_data.get('start_time')
        end_time = cleaned_data.get('end_time')

        if start_time and end_time and end_time <= start_time:
            self.add_error(
                'end_time',
                'เวลาสิ้นสุดต้องอยู่หลังเวลาเริ่มเรียน'
            )

        return cleaned_data
