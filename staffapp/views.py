import base64
import os
import json
import datetime
from django.utils.crypto import get_random_string
from io import BytesIO, StringIO
from datetime import datetime, timedelta, date, time
from django.utils import timezone
now = timezone.now()
from django.utils.timezone import localtime, now
from django.db.models import F, Q, Count
from PIL import Image
from django.core.management import call_command
from django.core.management.base import CommandError
from django.views.decorators.http import require_http_methods

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.files.storage import FileSystemStorage
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.csrf import csrf_protect, csrf_exempt
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.core.exceptions import ValidationError  
from django.contrib.auth.decorators import user_passes_test
from django.db import transaction

from django.views.decorators.http import require_POST, require_GET
from django.contrib import messages

from django.core.paginator import Paginator
from .forms import StudentForm, EnrollmentForm, ScheduleForm, SubjectForm
from .forms import StaffClassSessionForm
from staffapp.forms import EmployeeCreateForm, EmployeeEditForm, EmployeeProfileForm
from staffapp.utils import haversine
from django.contrib.auth.models import User

from qrcheck.models import Department, Building, Student, Classroom, Subject, Location
from qrcheck.models import AttendanceLog, UserLog, UserProfile, Enrollment, ClassSession, Schedule 
 
@login_required
def staff_dashboard(request):
     
    return render(request, 'staff_dashboard.html')
    
# =====================================
# create auto for qr
# ===================================== 
@login_required
@require_http_methods(["GET", "POST"])
def staff_generate_sessions(request):

    output = None
    weeks = 8

    if request.method == "POST":

        try:
            weeks = int(request.POST.get('weeks', 8))

            if weeks < 1 or weeks > 52:
                raise ValueError(
                    "กรุณากำหนดจำนวนสัปดาห์ระหว่าง 1-52"
                )

            result_output = StringIO()

            # เรียก Management Command เดิม
            call_command(
                'generate_sessions',
                weeks=weeks,
                base_url=request.build_absolute_uri('/'),
                stdout=result_output,
                stderr=result_output
            )

            output = result_output.getvalue()

            messages.success(
                request,
                "ดำเนินการสร้าง ClassSession และ QR Code เรียบร้อยแล้ว"
            )

        except (ValueError, CommandError) as e:
            messages.error(request, str(e))

    return render(request, 'staff_generate_sessions.html', {
        'weeks': weeks,
        'output': output,
    })
     
def is_qr_staff(user):

    if not user.is_authenticated:
        return False

    return (
        user.is_staff
        or user.is_superuser
        or UserProfile.objects.filter(
            user=user,
            role='staff'
        ).exists()
    )
  
@login_required
@user_passes_test(is_qr_staff)
def staff_session_edit(request, pk):

    session = get_object_or_404(
        ClassSession.objects.select_related(
            'subject',
            'classroom',
            'classroom__building'
        ),
        pk=pk
    )

    if request.method == 'POST':

        form = StaffClassSessionForm(
            request.POST,
            instance=session
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                'Class Session updated successfully.'
            )

            return redirect('staff_qr_management')

    else:

        form = StaffClassSessionForm(instance=session)

    return render(
        request,
        'staff_session_edit.html',
        {
            'form': form,
            'session': session,
        }
    )
@login_required
@user_passes_test(is_qr_staff)
@require_POST
def staff_session_delete(request, pk):

    session = get_object_or_404(
        ClassSession,
        pk=pk
    )

    # ป้องกันการลบประวัติ Attendance
    if AttendanceLog.objects.filter(
        class_session=session
    ).exists():

        messages.error(
            request,
            'Cannot delete this session because '
            'attendance records already exist.'
        )

        return redirect('staff_qr_management')

    # เก็บชื่อไฟล์ QR ก่อนลบ Session
    qr_file = session.qr_code

    session.delete()

    # ลบไฟล์ QR ออกจาก Media Storage
    if qr_file:
        qr_file.delete(save=False)

    messages.success(
        request,
        'Class Session deleted successfully.'
    )

    return redirect('staff_qr_management')
    
def get_qr_management_sessions(user):
    """
    Staff / Admin เห็นทุก Session
    Teacher เห็นเฉพาะ Session ที่ตนเองสร้าง
    หรือเป็นผู้สอนประจำวิชา
    """

    # Admin หรือ Staff
    is_staff_role = (
        user.is_staff
        or user.is_superuser
        or UserProfile.objects.filter(
            user=user,
            role='staff'
        ).exists()
    )

    if is_staff_role:
        return (
            ClassSession.objects
            .select_related(
                'subject',
                'classroom',
                'classroom__building',
                'subject__teacher',
                'subject__teacher__user',
                'user'
            )
            .distinct()
        )

    # Teacher
    return get_teacher_sessions(user)
          
@login_required
@user_passes_test(is_qr_staff)
def staff_qr_management(request):

    sessions = get_qr_management_sessions(request.user)

    # Filters
    subject_id = request.GET.get('subject', '')
    semester = request.GET.get('semester', '')
    year = request.GET.get('year', '')

    if subject_id:
        sessions = sessions.filter(subject_id=subject_id)

    if semester:
        sessions = sessions.filter(semester=semester)

    if year.isdigit():
        sessions = sessions.filter(year=int(year))
    elif year:
        year = ''

    # Annotate Attendance
    sessions = sessions.annotate(
        checked_count=Count(
            'attendancelog__student',
            distinct=True
        )
    ).order_by(
        '-date',
        'start_time'
    )

    # Filter options
    all_sessions = get_qr_management_sessions(request.user)

    subjects = Subject.objects.filter(
        classsession__in=all_sessions
    ).distinct().order_by('name')

    semesters = (
        all_sessions.exclude(semester__isnull=True)
        .exclude(semester='')
        .values_list('semester', flat=True)
        .distinct()
        .order_by('semester')
    )

    years = (
        all_sessions.exclude(year__isnull=True)
        .values_list('year', flat=True)
        .distinct()
        .order_by('-year')
    )

    # Statistics
    total_sessions = sessions.count()

    total_checked = AttendanceLog.objects.filter(
        class_session__in=sessions
    ).values('student_id', 'class_session_id').distinct().count()

    context = {
        'sessions': sessions,
        'subjects': subjects,
        'semesters': semesters,
        'years': years,

        'selected_subject': subject_id,
        'selected_semester': semester,
        'selected_year': year,

        'total_sessions': total_sessions,
        'total_checked': total_checked,
    }

    return render(
        request,
        'staff_qr_management.html',
        context
    )   
 
@login_required
def location_view(request):
    locations = Location.objects.all().order_by("name")

    locationid = request.GET.get("locationid")
    location = None

    if locationid:
        location = get_object_or_404(Location, pk=locationid)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        latitude = request.POST.get("latitude") or None
        longitude = request.POST.get("longitude") or None

        if not name:
            messages.error(request, "กรุณากรอกชื่อสถานที่")
        else:
            if location:
                # Update existing location
                location.name = name
                location.latitude = latitude
                location.longitude = longitude
                location.save()

                messages.success(request, "แก้ไขข้อมูลสถานที่เรียบร้อยแล้ว")
            else:
                # Create new location
                Location.objects.create(
                    name=name,
                    latitude=latitude,
                    longitude=longitude
                )

                messages.success(request, "เพิ่มสถานที่เรียบร้อยแล้ว")

            return redirect("location_view")

    return render(request, "location_management.html", {
        "locations": locations,
        "location": location,
    })

@require_POST
def delete_location(request, locationid):
    location = get_object_or_404(Location, pk=locationid)
    location.delete()

    messages.success(request, "ลบสถานที่เรียบร้อยแล้ว")
    return redirect("location_view")

@login_required
def building_view(request):
    buildings = Building.objects.select_related("location").order_by("name")
    locations = Location.objects.all().order_by("name")

    buildingid = request.GET.get("buildingid")
    building = get_object_or_404(Building, pk=buildingid) if buildingid else None

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        location_id = request.POST.get("location")
        radius_km = request.POST.get("radius_km", "3")

        if not name or not location_id:
            messages.error(request, "กรุณากรอกชื่อสำนักงานและเลือก Location")
        else:
            selected_location = get_object_or_404(
                Location, pk=location_id
            )

            try:
                radius_km = float(radius_km)
                if radius_km <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                messages.error(request, "กรุณาระบุรัศมีเป็นตัวเลขที่มากกว่า 0")
                return render(request, "building_management.html", {
                    "buildings": buildings,
                    "locations": locations,
                    "building": building,
                })

            if building:
                building.name = name
                building.location = selected_location
                building.radius_km = radius_km
                building.save()
                messages.success(request, "แก้ไขสำนักงานเรียบร้อยแล้ว")
            else:
                Building.objects.create(
                    name=name,
                    location=selected_location,
                    radius_km=radius_km
                )
                messages.success(request, "เพิ่มสำนักงานเรียบร้อยแล้ว")

            return redirect("building")

    return render(request, "building_management.html", {
        "buildings": buildings,
        "locations": locations,
        "building": building,
    })

@require_POST
def delete_building(request, buildingid):
    building = get_object_or_404(Building, pk=buildingid)
    building.delete()
    messages.success(request, "ลบสำนักงานเรียบร้อยแล้ว")
    return redirect("building")

def is_staff_member(user):
    if not user.is_authenticated:
        return False

    if user.is_superuser or user.is_staff:
        return True

    try:
        return user.userprofile.role == "staff"
    except Profile.DoesNotExist:
        return False
    
@login_required
def classroom_view(request):
    classrooms = Classroom.objects.select_related("building").order_by("room_number")
    buildings = Building.objects.all().order_by("name")

    classroomid = request.GET.get("classroomid")
    classroom = get_object_or_404(Classroom, pk=classroomid) if classroomid else None

    if request.method == "POST":
        room_number = request.POST.get("room_number", "").strip()
        building_id = request.POST.get("building")
        
        if not room_number or not building_id:
            messages.error(request, "กรุณากรอกเลขห้องเรียนและเลือกอาคาร")
        else:
            selected_building = get_object_or_404(
                Building, pk=building_id
            )

            if classroom:
                classroom.room_number = room_number
                classroom.building = selected_building
              
                classroom.save()
                messages.success(request, "แก้ไขเลขห้องเรียนรียบร้อยแล้ว")
            else:
                Classroom.objects.create(
                    room_number=room_number,
                    building=selected_building,
                )
                messages.success(request, "เพิ่มเลขห้องเรียนเรียบร้อยแล้ว")

            return redirect("classroom")

    return render(request, "classroom_management.html", {
        "classrooms": classrooms,
        "buildings": buildings,
        "classroom": classroom,
    })

@require_POST
def delete_classroom(request, classroomid):
    classroom = get_object_or_404(Classroom, pk=classroomid)
    classroom.delete()
    messages.success(request, "ลบเลขห้องเรียนเรียบร้อยแล้ว")
    return redirect("classroom")
    
@login_required
def department_view(request):
    departments = Department.objects.all().order_by("name")

    departmentid = request.GET.get("departmentid")
    department = None

    if departmentid:
        department = get_object_or_404(Department, pk=departmentid)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        
        if not name:
            messages.error(request, "กรุณากรอกชื่อหน่วยงาน")
        else:
            if department:
                # Update existing department
                department.name = name
                department.save()

                messages.success(request, "แก้ไขข้อมูลหน่วยงานเรียบร้อยแล้ว")
            else:
                # Create new department
                Department.objects.create(
                    name=name,
                )

                messages.success(request, "เพิ่มหน่วยงานเรียบร้อยแล้ว")

            return redirect("department")

    return render(request, "department_management.html", {
        "departments": departments,
        "department": department,
    })
    
@require_POST
def delete_department(request, departmentid):
    department = get_object_or_404(Department, pk=departmentid)
    department.delete()

    messages.success(request, "ลบหน่วยงานเรียบร้อยแล้ว")
    return redirect("department")
    
@login_required
def subject_list(request):

    subjects = Subject.objects.select_related(
        'teacher',
        'teacher__user'
    ).order_by('code')

    return render(request, 'subject_list.html', {
        'subjects': subjects,
    })

@login_required
def subject_add(request):

    if request.method == 'POST':
        form = SubjectForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'เพิ่มรายวิชาเรียบร้อยแล้ว'
            )

            return redirect('subject_list')

    else:
        form = SubjectForm()

    return render(request, 'subject_form.html', {
        'form': form,
        'title': 'เพิ่มรายวิชา',
    })

@login_required
def subject_edit(request, pk):

    subject = get_object_or_404(Subject, pk=pk)

    if request.method == 'POST':
        form = SubjectForm(request.POST, instance=subject)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'แก้ไขรายวิชาเรียบร้อยแล้ว'
            )

            return redirect('subject_list')

    else:
        form = SubjectForm(instance=subject)

    return render(request, 'subject_form.html', {
        'form': form,
        'title': 'แก้ไขรายวิชา',
        'subject': subject,
    })

@login_required
def subject_delete(request, pk):

    subject = get_object_or_404(Subject, pk=pk)

    if request.method == 'POST':

        # ตรวจสอบข้อมูลที่เชื่อมโยงก่อนลบ
        has_sessions = ClassSession.objects.filter(
            subject=subject
        ).exists()

        has_schedules = Schedule.objects.filter(
            subject=subject
        ).exists()

        has_enrollments = Enrollment.objects.filter(
            subject=subject
        ).exists()

        if has_sessions or has_schedules or has_enrollments:

            messages.error(
                request,
                'ไม่สามารถลบรายวิชานี้ได้ เนื่องจากมีข้อมูล '
                'Schedule, ClassSession หรือ Enrollment เชื่อมโยงอยู่'
            )

        else:
            subject.delete()

            messages.success(
                request,
                'ลบรายวิชาเรียบร้อยแล้ว'
            )

    return redirect('subject_list')

# ---------------------------------
# Employee List
# ---------------------------------
#@employee_manager_required
@login_required
def employee_list(request):

    employees = UserProfile.objects.select_related(
        'user', 'department'
    ).order_by('user__first_name', 'user__username')

    search = request.GET.get('q', '').strip()
    role = request.GET.get('role', '')
    department = request.GET.get('department', '')

    if search:
        employees = employees.filter(
            Q(user__username__icontains=search) |
            Q(user__first_name__icontains=search) |
            Q(user__last_name__icontains=search) |
            Q(phone__icontains=search)
        )

    if role:
        employees = employees.filter(role=role)

    if department:
        employees = employees.filter(department_id=department)

    from qrcheck.models import Department

    context = {
        'employees': employees,
        'departments': Department.objects.all(),
        'search': search,
        'selected_role': role,
        'selected_department': department,
        'total_employees': UserProfile.objects.count(),
        'active_employees': UserProfile.objects.filter(
            user__is_active=True
        ).count(),
        'inactive_employees': UserProfile.objects.filter(
            user__is_active=False
        ).count(),
    }

    return render(request, 'employee_list.html', context)


# ---------------------------------
# Add Employee
# ---------------------------------
#@employee_manager_required
@login_required
def employee_add(request):

    if request.method == 'POST':
        user_form = EmployeeCreateForm(request.POST)
        profile_form = EmployeeProfileForm(request.POST)

        if user_form.is_valid() and profile_form.is_valid():

            with transaction.atomic():
                user = user_form.save()

                profile = profile_form.save(commit=False)
                profile.user = user
                profile.save()

            messages.success(request, 'เพิ่มพนักงานเรียบร้อยแล้ว')
            return redirect('employee_list')

    else:
        user_form = EmployeeCreateForm()
        profile_form = EmployeeProfileForm()

    return render(request, 'employee_form.html', {
        'user_form': user_form,
        'profile_form': profile_form,
        'title': 'Add Employee',
        'button_text': 'บันทึกข้อมูล',
    })


# ---------------------------------
# Edit Employee
# ---------------------------------
#@employee_manager_required
@login_required
def employee_edit(request, pk):

    profile = get_object_or_404(
        UserProfile.objects.select_related('user'),
        pk=pk
    )

    user = profile.user

    if request.method == 'POST':
        user_form = EmployeeEditForm(request.POST, instance=user)
        profile_form = EmployeeProfileForm(
            request.POST,
            instance=profile
        )

        if user_form.is_valid() and profile_form.is_valid():

            with transaction.atomic():
                user_form.save()
                profile_form.save()

            messages.success(request, 'แก้ไขข้อมูลพนักงานเรียบร้อยแล้ว')
            return redirect('employee_list')

    else:
        user_form = EmployeeEditForm(instance=user)
        profile_form = EmployeeProfileForm(instance=profile)

    return render(request, 'employee_form.html', {
        'user_form': user_form,
        'profile_form': profile_form,
        'employee': profile,
        'title': 'Edit Employee',
        'button_text': 'บันทึกการแก้ไข',
    })


# ---------------------------------
# Activate / Deactivate Employee
# ---------------------------------
#@employee_manager_required
@login_required
def employee_toggle_active(request, pk):

    if request.method != 'POST':
        return redirect('employee_list')

    profile = get_object_or_404(UserProfile, pk=pk)
    user = profile.user

    # ป้องกันการปิดบัญชีตัวเอง
    if user == request.user:
        messages.error(request, 'ไม่สามารถปิดใช้งานบัญชีของตัวเองได้')
        return redirect('employee_list')

    user.is_active = not user.is_active
    user.save(update_fields=['is_active'])

    if user.is_active:
        messages.success(request, 'เปิดใช้งานบัญชีเรียบร้อยแล้ว')
    else:
        messages.success(request, 'ปิดใช้งานบัญชีเรียบร้อยแล้ว')

    return redirect('employee_list')

# =====================================
# Student List
# =====================================
@login_required
def student_list(request):

    students = Student.objects.select_related(
        'department'
    ).order_by('student_id')

    search = request.GET.get('q', '').strip()
    department_id = request.GET.get('department', '')

    if search:
        students = students.filter(
            Q(student_id__icontains=search) |
            Q(full_name__icontains=search) |
            Q(email__icontains=search)
        )

    if department_id:
        students = students.filter(department_id=department_id)

    total_students = Student.objects.count()

    paginator = Paginator(students, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'students': page_obj,
        'page_obj': page_obj,
        'departments': Department.objects.all(),
        'search': search,
        'selected_department': department_id,
        'total_students': total_students,
        'filtered_count': paginator.count,
    }

    return render(request, 'student_list.html', context)


# =====================================
# Add Student
# =====================================
@login_required
def student_add(request):

    if request.method == 'POST':
        form = StudentForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, 'เพิ่มข้อมูลนักศึกษาเรียบร้อยแล้ว')
            return redirect('student_list')

    else:
        form = StudentForm()

    return render(request, 'student_form.html', {
        'form': form,
        'title': 'Add Student',
        'button_text': 'บันทึกข้อมูล',
    })


# =====================================
# Edit Student
# =====================================
@login_required
def student_edit(request, pk):

    student = get_object_or_404(Student, pk=pk)

    if request.method == 'POST':
        form = StudentForm(request.POST, instance=student)

        if form.is_valid():
            form.save()
            messages.success(request, 'แก้ไขข้อมูลนักศึกษาเรียบร้อยแล้ว')
            return redirect('student_list')

    else:
        form = StudentForm(instance=student)

    return render(request, 'student_form.html', {
        'form': form,
        'student': student,
        'title': 'Edit Student',
        'button_text': 'บันทึกการแก้ไข',
    })


# =====================================
# Delete Student
# =====================================
@login_required
def student_delete(request, pk):

    student = get_object_or_404(Student, pk=pk)

    if request.method == 'POST':
        student_name = student.full_name
        student.delete()

        messages.success(
            request,
            f'ลบข้อมูลนักศึกษา {student_name} เรียบร้อยแล้ว'
        )

    return redirect('student_list')
    

# =====================================
# Schedule List
# =====================================
@login_required
def schedule_list(request):

    schedules = Schedule.objects.select_related(
        'subject',
        'teacher',
        'teacher__user',
        'classroom',
        'classroom__building',
    ).order_by(
        'weekday',
        'start_time',
        'subject__name'
    )

    search = request.GET.get('q', '').strip()
    weekday = request.GET.get('weekday', '')
    semester = request.GET.get('semester', '').strip()
    year = request.GET.get('year', '').strip()
    teacher_id = request.GET.get('teacher', '')

    # ==================================
    # Dropdown Options
    # ==================================

    # Term 1, Term 2, Summer
    semester_options = Enrollment.SEMESTER_CHOICES

    # ปีการศึกษาที่มีอยู่ใน Schedule
    year_options = (
        Schedule.objects
        .exclude(year__isnull=True)
        .values_list('year', flat=True)
        .distinct()
        .order_by('-year')
    )

    # ==================================
    # Search
    # ==================================

    if search:
        schedules = schedules.filter(
            Q(subject__name__icontains=search) |
            Q(subject__code__icontains=search) |
            Q(teacher__user__first_name__icontains=search) |
            Q(teacher__user__last_name__icontains=search) |
            Q(classroom__room_number__icontains=search) |
            Q(classroom__building__name__icontains=search)
        )

    if weekday != '':
        schedules = schedules.filter(weekday=weekday)

    if semester:
        schedules = schedules.filter(semester=semester)

    if year:
        if year.isdigit():
            schedules = schedules.filter(year=int(year))
        else:
            messages.warning(request, 'ปีการศึกษาต้องเป็นตัวเลข')

    if teacher_id:
        schedules = schedules.filter(teacher_id=teacher_id)

    # ==================================
    # Pagination
    # ==================================

    paginator = Paginator(schedules, 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    # ==================================
    # Context
    # ==================================

    context = {
        'schedules': page_obj,
        'page_obj': page_obj,

        'teachers': UserProfile.objects.filter(
            role='teacher'
        ).select_related('user').order_by('user__first_name'),

        'search': search,
        'selected_weekday': weekday,
        'selected_semester': semester,
        'selected_year': year,
        'selected_teacher': teacher_id,

        'weekday_choices': Schedule._meta.get_field('weekday').choices,

        # เพิ่มสองตัวนี้
        'semester_options': semester_options,
        'year_options': year_options,

        'total_schedules': Schedule.objects.count(),
        'filtered_count': paginator.count,
    }

    return render(request, 'schedule_list.html', context)


# =====================================
# Add Schedule
# =====================================
@login_required
def schedule_add(request):

    if request.method == 'POST':
        form = ScheduleForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, 'เพิ่มตารางเรียนเรียบร้อยแล้ว')
            return redirect('schedule_list')

    else:
        form = ScheduleForm()

    return render(request, 'schedule_form.html', {
        'form': form,
        'title': 'Add Schedule',
        'button_text': 'บันทึกตารางเรียน',
    })

# =====================================
# Edit Schedule
# =====================================
@login_required
def schedule_edit(request, pk):

    schedule = get_object_or_404(Schedule, pk=pk)

    if request.method == 'POST':
        form = ScheduleForm(request.POST, instance=schedule)

        if form.is_valid():
            form.save()
            messages.success(request, 'แก้ไขตารางเรียนเรียบร้อยแล้ว')
            return redirect('schedule_list')

    else:
        form = ScheduleForm(instance=schedule)

    return render(request, 'schedule_form.html', {
        'form': form,
        'schedule': schedule,
        'title': 'Edit Schedule',
        'button_text': 'บันทึกการแก้ไข',
    })

# =====================================
# Delete Schedule
# =====================================
@login_required
def schedule_delete(request, pk):

    schedule = get_object_or_404(Schedule, pk=pk)

    if request.method == 'POST':
        schedule.delete()
        messages.success(request, 'ลบตารางเรียนเรียบร้อยแล้ว')

    return redirect('schedule_list')

# =====================================
# Enrollment List
# =====================================
@login_required
def enrollment_list(request):

    enrollments = Enrollment.objects.select_related(
        'student',
        'student__department',
        'subject',
    ).order_by(
        '-year',
        '-semester',
        'subject__name',
        'student__student_id',
    )
   

    search = request.GET.get('q', '').strip()
    subject_id = request.GET.get('subject', '')
    semester = request.GET.get('semester', '').strip()
    year = request.GET.get('year', '').strip()
    
    # ==================================
    # Dropdown Options
    # ==================================

    # Term 1, Term 2, Summer
    semester_options = Enrollment.SEMESTER_CHOICES

    # ปีการศึกษาที่มีอยู่ใน Enrollment
    year_options = (
        Enrollment.objects
        .exclude(year__isnull=True)
        .values_list('year', flat=True)
        .distinct()
        .order_by('-year')
    )
    
    # ==================================
    # Search
    # ==================================


    if search:
        enrollments = enrollments.filter(
            Q(student__student_id__icontains=search) |
            Q(student__full_name__icontains=search) |
            Q(subject__name__icontains=search) |
            Q(subject__code__icontains=search)
        )

    if subject_id:
        enrollments = enrollments.filter(
            subject_id=subject_id
        )

    if semester:
        enrollments = enrollments.filter(semester=semester)

    if year:
        if year.isdigit():
            enrollments = enrollments.filter(year=int(year))
        else:
            messages.warning(request, 'ปีการศึกษาต้องเป็นตัวเลข')
            
    # ==================================
    # Pagination
    # ==================================

    paginator = Paginator(enrollments, 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'enrollments': page_obj,
        'page_obj': page_obj,
        'subjects': Subject.objects.all().order_by('name'),
        'search': search,
        'selected_subject': subject_id,
        'selected_semester': semester,
        'selected_year': year,
        
        # เพิ่มสองตัวนี้
        'semester_options': semester_options,
        'year_options': year_options,

        'total_enrollments': Enrollment.objects.count(),
        'filtered_count': paginator.count,
    }

    return render(request,'enrollment_list.html',context)

# =====================================
# Add Enrollment
# =====================================
@login_required
def enrollment_add(request):

    if request.method == 'POST':
        form = EnrollmentForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'ลงทะเบียนนักศึกษาเรียบร้อยแล้ว'
            )
            return redirect('enrollment_list')

    else:
        form = EnrollmentForm()

    return render(request,'enrollment_form.html',
        {
            'form': form,
            'title': 'Add Enrollment',
            'button_text': 'บันทึกการลงทะเบียน',
        }
    )


# =====================================
# Edit Enrollment
# =====================================
@login_required
def enrollment_edit(request, pk):

    enrollment = get_object_or_404(
        Enrollment.objects.select_related(
            'student',
            'subject'
        ),
        pk=pk
    )

    if request.method == 'POST':
        form = EnrollmentForm(
            request.POST,
            instance=enrollment
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'แก้ไขข้อมูลการลงทะเบียนเรียบร้อยแล้ว'
            )
            return redirect('enrollment_list')

    else:
        form = EnrollmentForm(instance=enrollment)

    return render(request,'enrollment_form.html',
        {
            'form': form,
            'enrollment': enrollment,
            'title': 'Edit Enrollment',
            'button_text': 'บันทึกการแก้ไข',
        }
    )


# =====================================
# Delete Enrollment
# =====================================
@login_required
def enrollment_delete(request, pk):

    enrollment = get_object_or_404(
        Enrollment.objects.select_related(
            'student',
            'subject'
        ),
        pk=pk
    )

    if request.method == 'POST':
        enrollment.delete()

        messages.success(
            request,
            'ลบรายการลงทะเบียนเรียบร้อยแล้ว'
        )

    return redirect('enrollment_list')
# =====================================
# create auto for qr
# ===================================== 
@login_required
@require_http_methods(["GET", "POST"])
def staff_generate_sessions(request):

    output = None
    weeks = 8

    if request.method == "POST":

        try:
            weeks = int(request.POST.get('weeks', 8))

            if weeks < 1 or weeks > 52:
                raise ValueError(
                    "กรุณากำหนดจำนวนสัปดาห์ระหว่าง 1-52"
                )

            result_output = StringIO()

            # เรียก Management Command เดิม
            call_command(
                'generate_sessions',
                weeks=weeks,
                base_url=request.build_absolute_uri('/'),
                stdout=result_output,
                stderr=result_output
            )

            output = result_output.getvalue()

            messages.success(
                request,
                "ดำเนินการสร้าง ClassSession และ QR Code เรียบร้อยแล้ว"
            )

        except (ValueError, CommandError) as e:
            messages.error(request, str(e))

    return render(request, 'staff_generate_sessions.html', {
        'weeks': weeks,
        'output': output,
    })
 
