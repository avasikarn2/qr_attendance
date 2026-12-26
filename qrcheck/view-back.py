import base64
import os
import json
import datetime
from django.utils.crypto import get_random_string
from io import BytesIO
from datetime import timedelta
from django.utils import timezone
now = timezone.now()
from datetime import date, time
from django.db.models import F
from PIL import Image
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.files.storage import FileSystemStorage
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.csrf import csrf_protect
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile

from django.views.decorators.http import require_POST
from django.contrib import messages

from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.models import User
from django.utils.timezone import localtime, now
from qrcheck.models import Department, Building, Student, Classroom, Subject
from qrcheck.models import AttendanceLog, UserLog, UserProfile, Enrollment, ClassSession, Schedule
from qrcheck.forms import  SignUpForm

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
            return redirect('dashboard')
        
        else:
            messages.error(request, "Invalid login credentials")
            return redirect('login')

    return render(request, 'login.html')
    
@csrf_protect
def dashboard_view(request):
     
    return render(request, 'dashboard.html')
  
@login_required
def qrcreate_view(request):
    
    subjects = Subject.objects.all()
    classrooms = Classroom.objects.all()
    buildings = Building.objects.all()
    qr_code_url = None
    code_data = None
    error = None

    if request.method == 'POST':
        subject_id = request.POST.get('subject')
        classroom_id = request.POST.get('classroom')
        building_id = request.POST.get('building')
        date = request.POST.get('date')
        start_time = request.POST.get('start_time')
        end_time = request.POST.get('end_time')

        if not subject_id or not classroom_id or not building_id:
            error = 'please select Subject, Student Room and Building'
        else:
            try:
                classroom = Classroom.objects.get(id=classroom_id, building_id=building_id)
                subject = Subject.objects.get(id=subject_id)

                # 🔹 generate unique token
                import uuid
                qr_token = uuid.uuid4().hex
                session_code = f"S{get_random_string(8).upper()}"
                start_dt = timezone.make_aware(datetime.combine(date, start_time))

                end_dt = timezone.make_aware(datetime.combine(date, end_time))

                session = ClassSession.objects.create(
                    subject=subject,
                    classroom=classroom,
                    date=date,
                    start_time=start_time,
                    end_time=end_time,
                    user=request.user,
                    qr_token=qr_token,   # ต้องมี field qr_token ใน model
                    session_code=session_code,
                    active_from=start_dt,
                    active_until=end_dt
                )

                # generate QR
                qr_data = f"checkin:{qr_token}"
                import qrcode
                from io import BytesIO
                from django.core.files.base import ContentFile
                qr = qrcode.make(qr_data)
                buffer = BytesIO()
                qr.save(buffer, format="PNG")
                filename = f"qrcode_session_{session.id}_{now().strftime('%Y%m%d%H%M%S')}.png"
                session.qr_code.save(filename, ContentFile(buffer.getvalue()))
                session.save()

                qr_code_url = session.qr_code.url
                code_data = qr_data

            except (Classroom.DoesNotExist, Subject.DoesNotExist):
                error = 'information is incorrect'

    return render(request, 'qrcreate.html', {
        'subjects': subjects,
        'classrooms': classrooms,
        'buildings': buildings,
        'qr_code_url': qr_code_url,
        'code_data': code_data,
        'error': error
    })
    



def get_classrooms(request):
    building_id = request.GET.get('building_id')

    classrooms = Classroom.objects.filter(
        building_id=building_id
    ).values('id', 'room_number')

    return JsonResponse({
        'classrooms': list(classrooms)
    })
    
@login_required
def teacher_qr_preview_tabs(request):
    teacher = request.user
    sessions = ClassSession.objects.filter(user=teacher).order_by('date', 'start_time')

    # list ของวิชาที่ครูสอน
    subjects = Subject.objects.filter(teacher__user=teacher)

    # group สัปดาห์ (ปี + หมายเลขสัปดาห์ ISO)
    weeks = sessions.dates('date', 'week')

    return render(request, 'teacher_qr_preview_tabs.html', {
        'sessions': sessions,
        'subjects': subjects,
        'weeks': weeks
    })

@csrf_protect
def report_view(request):
     
    return render(request, 'report.html')   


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

@csrf_protect
def student_checkin(request):
     
    return render(request, 'student_checkin.html')   

from django.shortcuts import render, get_object_or_404
from django.utils import timezone
from datetime import datetime, timedelta, date
from .telegram_notify import notify_teacher  # ฟังก์ชันของคุณ

def checkin_form_view(request):
    """
    Handle student check-in via QR token or manual session_code.
    GET: render template with session info
    POST: student submits token or session_code + student_id
    """

    # 1️⃣ ดึง token หรือ session_code
    token = request.GET.get('token') or request.POST.get('token')
    session_code = request.POST.get('session_code')  # optional manual

    if not token and not session_code:
        return render(request, 'checkin_result.html', {'message': '❌ ต้องมี QR token หรือ session code'})

    # 2️⃣ ดึง session จาก token หรือ session_code
    try:
        if token:
            session = get_object_or_404(ClassSession, qr_token=token)
        else:
            session = get_object_or_404(ClassSession, session_code=session_code)
    except:
        return render(request, 'checkin_result.html', {'message': '❌ QR token / session code ไม่ถูกต้อง'})

    # 3️⃣ ตรวจ active_from / active_until
    now = timezone.now()
    if session.active_from and now < session.active_from:
        return render(request, 'checkin_result.html', {'message': '❌ QR code ยังไม่สามารถใช้ได้'})
    if session.active_until and now > session.active_until:
        return render(request, 'checkin_result.html', {'message': '❌ QR code หมดอายุแล้ว'})

    # 4️⃣ GET -> render template student_checkin.html
    if request.method == 'GET':
        teacher_name = session.user.get_full_name() if session.user else (
            session.subject.teacher.user.get_full_name() if getattr(session.subject, 'teacher', None) else ""
        )
        context = {
            'token': session.qr_token,
            'session_code': session.session_code,
            'subject': session.subject.name,
            'teacher': teacher_name,
            'building': session.classroom.building.name if session.classroom and session.classroom.building else '',
            'classroom': session.classroom.room_number if session.classroom else '',
            'date': session.date,
            'start_time': session.start_time,
            'end_time': session.end_time,
        }
        return render(request, 'student_checkin.html', context)

    # 5️⃣ POST -> process check-in
    student_id = request.POST.get('student_id')
    if not student_id:
        return render(request, 'checkin_result.html', {'message': '❌ กรุณากรอกรหัสนักศึกษา'})

    # ตรวจ student
    try:
        student = Student.objects.get(student_id=student_id)
    except Student.DoesNotExist:
        return render(request, 'checkin_result.html', {'message': '❌ ไม่พบรหัสนักศึกษานี้'})

    # ตรวจวันตรงกับ session
    if session.date != date.today():
        return render(request, 'checkin_result.html', {'message': '❌ วันนี้ไม่ใช่วันสอนคาบนี้'})

    # ตรวจเวลา interval
    now_time = datetime.now().time()
    if not (session.start_time <= now_time <= session.end_time):
        return render(request, 'checkin_result.html', {'message': '❌ ยังไม่ถึงเวลาหรือหมดเวลาเช็กอิน'})

    # ตรวจเช็กอินซ้ำ
    if AttendanceLog.objects.filter(student=student, class_session=session).exists():
        return render(request, 'checkin_result.html', {'message': '❌ คุณได้เช็กอินแล้วสำหรับคาบนี้'})

    # คำนวณสถานะ on_time / late
    start_dt = datetime.combine(session.date, session.start_time)
    late_threshold = start_dt + timedelta(minutes=15)
    status = 'on_time' if datetime.now() <= late_threshold else 'late'

    # สร้าง AttendanceLog
    AttendanceLog.objects.create(
        student=student,
        class_session=session,
        status=status,
        checkin_time=timezone.now()
    )
    
    # ส่ง Telegram notification
    notify_teacher(session, student)

    return render(request, 'checkin_result.html', {'message': f'✅ เช็กอินสำเร็จ ({status})'})
    
@csrf_protect
def checkin_result(request):
     
    return render(request, 'checkin_result.html')
    
@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, 'You have been logged out.')
    return redirect('login')