import base64
import os
import json
import datetime
import telegram
from django.utils.crypto import get_random_string
from io import BytesIO
from datetime import datetime, timedelta, date, time
from django.utils import timezone
now = timezone.now()
from django.utils.timezone import localtime, now
from django.db.models import F
from django.db.models import Q, Count
from PIL import Image
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.files.storage import FileSystemStorage
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.csrf import csrf_protect
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.views.decorators.http import require_http_methods
from django.views.decorators.http import require_POST, require_GET
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.models import User

from django.urls import reverse
from qrcheck.models import Department, Building, Student, Classroom, Subject
from qrcheck.models import AttendanceLog, UserLog, UserProfile, Enrollment, ClassSession, Schedule
from qrcheck.forms import  SignUpForm

from .telegram_notify import telegram_notify

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

@csrf_protect
def main_view(request):
     
    return render(request, 'main.html')
    
@csrf_protect
def signup_view(request):
    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            phone = form.cleaned_data.get('phone')
            department = form.cleaned_data.get('department_name')
            telegram_chat_id = form.cleaned_data.get('telegram_chat_id')
            UserProfile.objects.create(
                user=user,
                phone=phone,
                department=department,
                telegram_chat_id=telegram_chat_id,
                
            )
            messages.success(request, ' ลงทะเบียนสำเร็จ Signed up successfully')
            return redirect('login')  # Redirect after successful signup
    else:
        form = SignUpForm()
    return render(request, 'signup.html', {'form': form})
  
@csrf_protect
def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            login(request, user)
            messages.success(request, f'🎉 ยินดีต้อนรับ {user.username}')
            return redirect('teacher_main')
        
        else:
            messages.error(request, "Invalid login credentials")
            return redirect('login')

    return render(request, 'login.html')
    
@csrf_protect
def staff_login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)

        if user is not None:
            if user.userprofile.role in ['staff', 'admin']:  # ✅ login ได้เฉพาะ staff หรือ admin
                login(request, user)
                messages.success(request, 'Staff login successful 🎉')
                return redirect('staff_dashboard')
            else:
                messages.error(request, 'You are not authorized to access staff area ❌')
                return redirect('main')  # ไปหน้า main.html
        else:
            messages.error(request, 'Invalid username or password ❌')
            return redirect('staff_login')  # ไปหน้า staff_lgoin.html

    return render(request, 'staff_login.html')  
    
@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, 'You have been logged out.')
    return redirect('login')   
    
@csrf_protect
def teacher_main_view(request):
     
    return render(request, 'teacher_main.html')
  

def notify_teacher(session, student):
    """
    ฟังก์ชันส่งข้อความไปยัง Telegram teacher (ตัวอย่าง)
    - คุณต้องมี teacher.telegram_chat_id เก็บใน model
    - และต้อง config TELEGRAM_BOT_TOKEN ใน settings
    """
    import requests
    from django.conf import settings

    teacher = None
    if session.user:
        teacher = session.user
    elif getattr(session.subject, 'teacher', None):
        teacher = session.subject.teacher.user

    if not teacher or not hasattr(teacher, "telegram_chat_id"):
        return  # ไม่มี chat id ก็ไม่ส่ง

    bot_token = settings.TELEGRAM_BOT_TOKEN
    chat_id = teacher.telegram_chat_id
    msg = f"📢 Student {student.student_id} ({student.first_name} {student.last_name}) checked in for {session.subject.name}."

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        requests.post(url, data={"chat_id": chat_id, "text": msg})
    except Exception as e:
        print("Telegram error:", e)



@require_http_methods(["GET", "POST"])
def scan_qr(request, token):

    # -----------------------------------------
    # 1. Find ClassSession by QR token
    # -----------------------------------------
    session = get_object_or_404(
        ClassSession.objects.select_related(
            'subject',
            'subject__teacher',
            'subject__teacher__user',
            'classroom',
            'classroom__building',
            'classroom__building__location',
        ),
        qr_token=token
    )

    context = {
        'session': session,
        'stage': 'student_id',
        'student': None,
        'error': None,
        'success': None,
    }

    # -----------------------------------------
    # 2. GET: Show Student ID form
    # -----------------------------------------
    if request.method == 'GET':
        return render(request, 'scan_qr.html', context)

    action = request.POST.get('action')

    student_id = request.POST.get('student_id', '').strip()

    if not student_id:
        context['error'] = 'Please enter your Student ID.'
        return render(request, 'scan_qr.html', context)

    # -----------------------------------------
    # 3. Verify Student ID
    # -----------------------------------------
    try:
        student = Student.objects.get(student_id=student_id)
    except Student.DoesNotExist:
        context['error'] = 'Student ID not found. Please check again.'
        return render(request, 'scan_qr.html', context)

    context['student'] = student

    # -----------------------------------------
    # 4. Check student enrollment
    # -----------------------------------------
    enrolled = Enrollment.objects.filter(
        student=student,
        subject=session.subject,
        semester=session.semester,
        year=session.year,
    ).exists()

    if not enrolled:
        context['error'] = (
            'You are not enrolled in this subject '
            'for this semester and academic year.'
        )
        return render(request, 'scan_qr.html', context)

    # -----------------------------------------
    # 5. First POST: Show confirmation page
    # -----------------------------------------
    if action == 'verify_student':

        context['stage'] = 'confirm'

        return render(request, 'scan_qr.html', context)

    # -----------------------------------------
    # 6. Second POST: Student presses Check In
    # -----------------------------------------
    if action == 'checkin':

        now = timezone.now()
        local_now = timezone.localtime(now)
        today = timezone.localdate()

        # Session must be on today's date
        if session.date != today:
            context['error'] = (
                'This QR Code is not valid for today.'
            )
            context['stage'] = 'confirm'
            return render(request, 'scan_qr.html', context)

        # Check optional active time window
        if session.active_from and now < session.active_from:
            context['error'] = 'Check-in is not open yet.'
            context['stage'] = 'confirm'
            return render(request, 'scan_qr.html', context)

        if session.active_until and now > session.active_until:
            context['error'] = 'This QR Code has expired.'
            context['stage'] = 'confirm'
            return render(request, 'scan_qr.html', context)

        # Do not accept check-in after the class end time
        if local_now.time() > session.end_time:
            context['error'] = 'The check-in period has ended.'
            context['stage'] = 'confirm'
            return render(request, 'scan_qr.html', context)
            
            
        # -------------------------------------
        # GPS Validation
        # -------------------------------------

        # Building assigned to this class session
        building_obj = (
            session.classroom.building
            if session.classroom
            else None
        )

        if not building_obj or not building_obj.location:
            context['error'] = (
                'The classroom building has no GPS location configured.'
            )
            context['stage'] = 'confirm'
            return render(request, 'scan_qr.html', context)

        location_obj = building_obj.location

        if (
            location_obj.latitude is None
            or location_obj.longitude is None
        ):
            context['error'] = (
                'The building GPS coordinates have not been configured.'
            )
            context['stage'] = 'confirm'
            return render(request, 'scan_qr.html', context)

        # Receive GPS coordinates from mobile browser
        try:
            student_lat = float(request.POST.get('latitude'))
            student_lon = float(request.POST.get('longitude'))

            if not (
                -90 <= student_lat <= 90
                and -180 <= student_lon <= 180
            ):
                raise ValueError

        except (TypeError, ValueError):
            context['error'] = (
                'GPS location is required. '
                'Please allow location access and try again.'
            )
            context['stage'] = 'confirm'
            return render(request, 'scan_qr.html', context)

        # Calculate distance
        distance_km = haversine(
            student_lat,
            student_lon,
            location_obj.latitude,
            location_obj.longitude
        )

        # Check building radius
        allowed_radius = building_obj.radius_km

        if distance_km > allowed_radius:
            context['error'] = (
                f'You are outside the allowed check-in area. '
                f'Distance: {distance_km:.2f} km. '
                f'Allowed radius: {allowed_radius:.2f} km.'
            )
            context['stage'] = 'confirm'
            return render(request, 'scan_qr.html', context)

        # GPS Validation Passed
        
        # -------------------------------------
        # Prevent duplicate check-in
        # -------------------------------------
        with transaction.atomic():

            # Lock this session while checking duplicate
            locked_session = (
                ClassSession.objects
                .select_for_update()
                .get(pk=session.pk)
            )

            already_checked = AttendanceLog.objects.filter(
                student=student,
                class_session=locked_session
            ).exists()

            if already_checked:
                context['error'] = (
                    'You have already checked in for this class session.'
                )
                context['stage'] = 'confirm'
                return render(request, 'scan_qr.html', context)

            # ---------------------------------
            # Determine attendance status
            # ---------------------------------
            start_datetime = timezone.make_aware(
                datetime.combine(
                    session.date,
                    session.start_time
                ),
                timezone.get_current_timezone()
            )

            late_limit = start_datetime + timedelta(minutes=15)

            status = (
                'on_time'
                if now <= late_limit
                else 'late'
            )
            
            # ---------------------------------
            # Save AttendanceLog
            # ---------------------------------
            attendance = AttendanceLog.objects.create(
                student=student,
                class_session=locked_session,
                att_latitude=student_lat,
                att_longitude=student_lon,
                building=building_obj,
                status=status,
            )

        context.update({
            'stage': 'success',
            'success': True,
            'attendance': attendance,
            'attendance_status': status,
        })

        return render(request, 'scan_qr.html', context)

    # -----------------------------------------
    # Invalid action
    # -----------------------------------------
    context['error'] = 'Invalid request. Please scan the QR Code again.'

    return render(request, 'scan_qr.html', context)  


@login_required
def qrcreate_view(request):

    subjects = Subject.objects.all().order_by('name')
    classrooms = Classroom.objects.select_related(
        'building'
    ).all().order_by('building__name', 'room_number')
    buildings = Building.objects.all().order_by('name')
    
    # ดึง Semester Choices จาก Enrollment Model
    semester_options = Enrollment.SEMESTER_CHOICES
    
    # ดึงปีการศึกษาที่มีอยู่จริงจาก Enrollment
    year_options = (
        Enrollment.objects
        .exclude(year__isnull=True)
        .values_list('year', flat=True)
        .distinct()
        .order_by('-year')
    )

    qr_code_url = None
    scan_url = None
    code_data = None
    qr_token = None
    session_code = None
    error = None

    if request.method == 'POST':

        subject_id = request.POST.get('subject')
        classroom_id = request.POST.get('classroom')
        building_id = request.POST.get('building')

        date = request.POST.get('date')
        start_time = request.POST.get('start_time')
        end_time = request.POST.get('end_time')

        semester = request.POST.get('semester')
        year = request.POST.get('year')

        # --------------------------------
        # Validate required fields
        # --------------------------------
        if not all([
            subject_id,
            classroom_id,
            building_id,
            date,
            start_time,
            end_time,
            semester,
            year
        ]):
            error = 'Please complete all required fields.'

        else:
            try:

                classroom = Classroom.objects.get(
                    id=classroom_id,
                    building_id=building_id
                )

                subject = Subject.objects.get(
                    id=subject_id
                )

                # --------------------------------
                # Create ClassSession
                # --------------------------------
                with transaction.atomic():

                    qr_token = uuid.uuid4().hex

                    session_code = (
                        f"S{get_random_string(8).upper()}"
                    )

                    session = ClassSession.objects.create(
                        subject=subject,
                        classroom=classroom,
                        date=date,
                        start_time=start_time,
                        end_time=end_time,
                        semester=semester,
                        year=year,
                        user=request.user,
                        qr_token=qr_token,
                        session_code=session_code,
                    )

                    # --------------------------------
                    # Build absolute scan URL
                    # --------------------------------
                    scan_url = request.build_absolute_uri(
                        reverse(
                            'scan_qr',
                            kwargs={
                                'token': session.qr_token
                            }
                        )
                    )

                    # --------------------------------
                    # Generate QR with URL
                    # --------------------------------
                    qr = qrcode.make(scan_url)

                    buffer = BytesIO()
                    qr.save(buffer, format='PNG')

                    filename = (
                        f"qrcode_session_{session.id}_"
                        f"{timezone.localtime().strftime('%Y%m%d%H%M%S')}.png"
                    )

                    session.qr_code.save(
                        filename,
                        ContentFile(buffer.getvalue()),
                        save=True
                    )

                    buffer.close()

                    # --------------------------------
                    # Data for template
                    # --------------------------------
                    qr_code_url = session.qr_code.url

                    # QR now contains the actual URL
                    code_data = scan_url

            except (Classroom.DoesNotExist, Subject.DoesNotExist):
                error = 'Selected Subject, Classroom or Building is incorrect.'

            except Exception as e:
                error = f'Unable to create QR Code: {str(e)}'

    return render(request, 'qrcreate.html', {
        'subjects': subjects,
        'classrooms': classrooms,
        'buildings': buildings,
               
        'semester_options': semester_options,
        'year_options': year_options,
       
        'qr_code_url': qr_code_url,
        'scan_url': scan_url,
        'code_data': code_data,

        'qr_token': qr_token,
        'session_code': session_code,

        'error': error,
    })
