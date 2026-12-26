import base64
import os
import json
import datetime
import uuid
import qrcode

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

from django.views.decorators.http import require_POST, require_GET
from django.contrib import messages

from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.models import User

from qrcheck.models import Department, Building, Student, Classroom, Subject
from qrcheck.models import AttendanceLog, UserLog, UserProfile, Enrollment, ClassSession, Schedule
from qrcheck.forms import  SignUpForm
from staffapp.utils import haversine

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from django.urls import reverse
from django.db import transaction
from datetime import datetime, timedelta

from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse
from django.views.decorators.http import require_http_methods

def get_teacher_sessions(user):
    """
    แสดงคาบเรียนที่ครูเป็นผู้สร้าง
    หรือเป็นครูผู้สอนประจำวิชา
    """
    return (
        ClassSession.objects
        .filter(
            Q(user=user) |
            Q(subject__teacher__user=user)
        )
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
 
def get_classrooms(request):
    building_id = request.GET.get('building_id')

    classrooms = Classroom.objects.filter(
        building_id=building_id
    ).values('id', 'room_number')

    return JsonResponse({
        'classrooms': list(classrooms)
    })
 
@login_required
def teacher_dashboard(request):

    sessions = get_teacher_sessions(request.user).order_by(
        '-date', '-start_time'
    )  # fuctuion อยู่ด้านบน

    selected_session = None
    session_id = request.GET.get('session_id')

    if session_id:
        selected_session = sessions.filter(id=session_id).first()

    if not selected_session:
        selected_session = (
            sessions.filter(date=timezone.localdate())
            .order_by('start_time')
            .first()
        )

    if not selected_session:
        selected_session = sessions.first()

    # นับนักศึกษาที่ลงทะเบียนใน Session ที่เลือก
    total_students = 0

    if selected_session and selected_session.semester and selected_session.year:
        total_students = Enrollment.objects.filter(
            subject=selected_session.subject,
            semester=selected_session.semester,
            year=selected_session.year
        ).values('student_id').distinct().count()

    context = {
        'sessions': sessions,
        'selected_session': selected_session,
        'total_students': total_students,
    }

    return render(request, 'teacher_dashboard.html', context)


@login_required
@require_GET
def teacher_dashboard_data(request, session_id):

    session = get_object_or_404(
        get_teacher_sessions(request.user),
        id=session_id
    )

    # นักศึกษาที่ลงทะเบียนในรายวิชา ภาคเรียน และปีการศึกษานี้
    enrolled_student_ids = Enrollment.objects.filter(
        subject=session.subject,
        semester=session.semester,
        year=session.year
    ).values_list('student_id', flat=True).distinct()

    total_students = Enrollment.objects.filter(
        subject=session.subject,
        semester=session.semester,
        year=session.year
    ).values('student_id').distinct().count()

    # นับเฉพาะ Attendance ของนักศึกษาที่ลงทะเบียน
    attendance = (
        AttendanceLog.objects
        .filter(
            class_session=session,
            student_id__in=enrolled_student_ids
        )
        .select_related('student')
        .order_by('checkin_time')
    )

    checked_in = attendance.values('student_id').distinct().count()

    on_time = attendance.filter(status='on_time').values(
        'student_id'
    ).distinct().count()

    late = attendance.filter(status='late').values(
        'student_id'
    ).distinct().count()

    absent = max(total_students - checked_in, 0)

    attendance_rate = (
        round((checked_in / total_students) * 100, 1)
        if total_students > 0 else 0
    )

    records = []

    for log in attendance:
        records.append({
            'student_id': log.student.student_id,
            'student_name': log.student.full_name,
            'checkin_time': timezone.localtime(
                log.checkin_time
            ).strftime('%H:%M:%S'),
            'status': log.status,
             # GPS Coordinates
            'latitude': log.att_latitude,
            'longitude': log.att_longitude,
        })

    return JsonResponse({
        'total_students': total_students,
        'checked_in': checked_in,
        'on_time': on_time,
        'late': late,
        'absent': absent,
        'attendance_rate': attendance_rate,
        'records': records,
    })

#ฟังก์ชันนี้จะเป็นตัวกลางให้หน้าเว็บและ Excel ใช้ข้อมูลชุดเดียวกัน ลดโอกาสที่ตัวเลขในสองส่วนจะไม่ตรงกัน
def build_attendance_report(request):

    # Session ที่ครูคนนี้มีสิทธิ์ดู
    all_sessions = get_teacher_sessions(request.user)

    # ตัวเลือกสำหรับตัวกรอง
    subjects = (
        all_sessions
        .values('subject_id', 'subject__code', 'subject__name')
        .distinct()
        .order_by('subject__name')
    )

    semesters = (
        all_sessions
        .exclude(semester__isnull=True)
        .exclude(semester='')
        .values_list('semester', flat=True)
        .distinct()
        .order_by('semester')
    )

    years = (
        all_sessions
        .exclude(year__isnull=True)
        .values_list('year', flat=True)
        .distinct()
        .order_by('-year')
    )

    # ค่าที่เลือกจาก GET
    subject_id = request.GET.get('subject', '').strip()
    semester = request.GET.get('semester', '').strip()
    year = request.GET.get('year', '').strip()

    report_ready = (
        bool(subject_id)
        and bool(semester)
        and year.isdigit()
    )

    report_rows = []
    selected_sessions = ClassSession.objects.none()
    total_students = 0
    total_sessions = 0

    if report_ready:

        # เลือก Session ตามรายวิชา ภาคเรียน และปีการศึกษา
        selected_sessions = all_sessions.filter(
            subject_id=subject_id,
            semester=semester,
            year=int(year)
        ).order_by('date', 'start_time')

        total_sessions = selected_sessions.count()

        # นักศึกษาที่ลงทะเบียนในรายวิชานี้
        enrollments = (
            Enrollment.objects
            .filter(
                subject_id=subject_id,
                semester=semester,
                year=int(year)
            )
            .select_related('student')
            .order_by('student__student_id')
        )

        # ป้องกันนักศึกษาซ้ำ หากมี Enrollment ซ้ำในฐานข้อมูล
        students = Student.objects.filter(
            pk__in=enrollments.values('student_id')
        ).order_by('student_id')

        total_students = students.count()

        # สรุป Attendance แยกตามนักศึกษา
        attendance_stats = (
            AttendanceLog.objects
            .filter(
                class_session__in=selected_sessions,
                student_id__in=students.values('pk')
            )
            .values('student_id')
            .annotate(
                attended=Count(
                    'class_session',
                    distinct=True
                ),
                on_time=Count(
                    'class_session',
                    filter=Q(status='on_time'),
                    distinct=True
                ),
                late=Count(
                    'class_session',
                    filter=Q(status='late'),
                    distinct=True
                )
            )
        )

        stats_map = {
            item['student_id']: item
            for item in attendance_stats
        }

        for student in students:

            stats = stats_map.get(student.pk, {})

            attended = stats.get('attended', 0)
            on_time = stats.get('on_time', 0)
            late = stats.get('late', 0)

            absent = max(total_sessions - attended, 0)

            attendance_rate = (
                round((attended / total_sessions) * 100, 1)
                if total_sessions > 0 else 0
            )

            report_rows.append({
                'student_id': student.student_id,
                'student_name': student.full_name,
                'total_sessions': total_sessions,
                'attended': attended,
                'on_time': on_time,
                'late': late,
                'absent': absent,
                'attendance_rate': attendance_rate,
            })

    context = {
        'subjects': subjects,
        'semesters': semesters,
        'years': years,

        'selected_subject': subject_id,
        'selected_semester': semester,
        'selected_year': year,

        'report_ready': report_ready,
        'report_rows': report_rows,

        'total_students': total_students,
        'total_sessions': total_sessions,

        'selected_sessions': selected_sessions,
    }

    return context
    
#    use in classroom attendance report
@login_required
def attendance_report(request):

    context = build_attendance_report(request)

    return render(
        request,
        'attendance_report.html',
        context
    )
    
#    use in classroom attendance report
@login_required
def attendance_report_excel(request):

    context = build_attendance_report(request)

    if not context['report_ready']:
        messages.error(
            request,
            'กรุณาเลือกรายวิชา ภาคเรียน และปีการศึกษาก่อน Export'
        )
        return redirect('attendance_report')

    if not context['selected_sessions'].exists():
        messages.warning(
            request,
            'ไม่พบ Session ของรายวิชาและภาคเรียนที่เลือก'
        )
        return redirect(
            f"{reverse('attendance_report')}?{request.GET.urlencode()}"
        )

    subject = context['selected_sessions'].first().subject
    semester = context['selected_semester']
    year = context['selected_year']

    # สร้าง Workbook
    wb = Workbook()

    # =========================================
    # SHEET 1: SUMMARY
    # =========================================

    ws = wb.active
    ws.title = 'Summary'

    ws.merge_cells('A1:H1')
    ws['A1'] = 'ATTENDANCE SUMMARY REPORT'
    ws['A1'].font = Font(
        bold=True,
        size=16,
        color='FFFFFF'
    )
    ws['A1'].fill = PatternFill(
        'solid',
        fgColor='198754'
    )
    ws['A1'].alignment = Alignment(
        horizontal='center'
    )

    ws.merge_cells('A2:H2')
    ws['A2'] = f'Subject: {subject.code} - {subject.name}'

    ws.merge_cells('A3:H3')
    ws['A3'] = f'Semester: {semester} | Academic Year: {year}'

    ws.merge_cells('A4:H4')
    ws['A4'] = (
        f"Total Students: {context['total_students']} | "
        f"Total Sessions: {context['total_sessions']}"
    )

    headers = [
        'Student ID',
        'Student Name',
        'Total Sessions',
        'Attended',
        'On Time',
        'Late',
        'Absent',
        'Attendance Rate (%)',
    ]

    header_row = 6

    for col, header in enumerate(headers, 1):
        cell = ws.cell(
            row=header_row,
            column=col,
            value=header
        )
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(
            'solid',
            fgColor='0D6EFD'
        )
        cell.alignment = Alignment(
            horizontal='center'
        )

    for row_index, item in enumerate(
        context['report_rows'],
        start=header_row + 1
    ):

        values = [
            item['student_id'],
            item['student_name'],
            item['total_sessions'],
            item['attended'],
            item['on_time'],
            item['late'],
            item['absent'],
            item['attendance_rate'],
        ]

        for col, value in enumerate(values, 1):
            ws.cell(
                row=row_index,
                column=col,
                value=value
            )

    ws.freeze_panes = 'A7'
    ws.auto_filter.ref = (
        f"A6:H{header_row + len(context['report_rows'])}"
    )

    # =========================================
    # SHEET 2: ATTENDANCE DETAIL
    # =========================================

    detail = wb.create_sheet('Attendance Detail')

    detail_headers = [
        'Student ID',
        'Student Name',
        'Session Date',
        'Subject',
        'Start Time',
        'End Time',
        'Check-in Time',
        'Status',
    ]

    for col, header in enumerate(detail_headers, 1):
        cell = detail.cell(
            row=1,
            column=col,
            value=header
        )
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(
            'solid',
            fgColor='198754'
        )
        cell.alignment = Alignment(
            horizontal='center'
        )

    # นักศึกษาที่ลงทะเบียน
    enrolled_students = Student.objects.filter(
        pk__in=Enrollment.objects.filter(
            subject=subject,
            semester=semester,
            year=int(year)
        ).values('student_id')
    ).order_by('student_id')

    sessions = context['selected_sessions']

    # ดึง Attendance ของทุก Session
    logs = AttendanceLog.objects.filter(
        class_session__in=sessions,
        student__in=enrolled_students
    ).select_related(
        'student',
        'class_session',
        'class_session__subject'
    ).order_by('checkin_time')

    log_map = {}

    for log in logs:
        key = (log.student_id, log.class_session_id)

        if key not in log_map:
            log_map[key] = log

    row_num = 2

    for student in enrolled_students:

        for session in sessions:

            log = log_map.get(
                (student.pk, session.pk)
            )

            if log:
                checkin_time = timezone.localtime(
                    log.checkin_time
                ).strftime('%H:%M:%S')

                status = (
                    'On Time'
                    if log.status == 'on_time'
                    else 'Late'
                )
            else:
                checkin_time = ''
                status = 'Absent'

            detail.append([
                student.student_id,
                student.full_name,
                session.date.strftime('%d/%m/%Y'),
                session.subject.name,
                session.start_time.strftime('%H:%M'),
                session.end_time.strftime('%H:%M'),
                checkin_time,
                status,
            ])

            row_num += 1

    detail.freeze_panes = 'A2'

    detail.auto_filter.ref = (
        f'A1:H{max(row_num - 1, 1)}'
    )

    # =========================================
    # FORMAT COLUMN WIDTHS
    # =========================================

    summary_widths = [18, 28, 18, 14, 14, 14, 14, 22]

    for index, width in enumerate(summary_widths, 1):
        ws.column_dimensions[
            get_column_letter(index)
        ].width = width

    detail_widths = [18, 28, 18, 30, 14, 14, 18, 16]

    for index, width in enumerate(detail_widths, 1):
        detail.column_dimensions[
            get_column_letter(index)
        ].width = width

    # จัดแนวข้อมูล
    for sheet in [ws, detail]:
        for row in sheet.iter_rows():
            for cell in row:
                cell.alignment = Alignment(
                    vertical='center',
                    horizontal='center'
                    if cell.column not in [2, 4]
                    else 'left'
                )

    # =========================================
    # EXPORT FILE
    # =========================================

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    filename = (
        f'attendance_{subject.code}_'
        f'semester_{semester}_year_{year}.xlsx'
    )

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            'application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.sheet'
        )
    )

    response['Content-Disposition'] = (
        f'attachment; filename="{filename}"'
    )

    return response

#    use in teacher dashboard 

@login_required
@require_GET
def export_attendance_excel(request, session_id):

    # ตรวจสอบว่า Session นี้เป็นของอาจารย์ที่ Login อยู่
    session = get_object_or_404(
        get_teacher_sessions(request.user),
        id=session_id
    )

    # ดึงนักศึกษาที่ลงทะเบียนเรียนใน Subject / Semester / Year นี้
    enrolled_student_ids = Enrollment.objects.filter(
        subject=session.subject,
        semester=session.semester,
        year=session.year
    ).values_list('student_id', flat=True).distinct()

    students = Student.objects.filter(
        id__in=enrolled_student_ids
    ).order_by('student_id')

    # ดึงข้อมูล AttendanceLog ของ Session นี้
    attendance_logs = AttendanceLog.objects.filter(
        class_session=session
    ).select_related('student')

    attendance_map = {
        log.student_id: log
        for log in attendance_logs
    }

    # สร้าง Excel Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"

    # หัวรายงาน
    ws.merge_cells('A1:G1')
    ws['A1'] = 'ATTENDANCE REPORT'
    ws['A1'].font = Font(size=18, bold=True, color='FFFFFF')
    ws['A1'].fill = PatternFill(
        start_color='198754',
        end_color='198754',
        fill_type='solid'
    )
    ws['A1'].alignment = Alignment(horizontal='center')

    teacher_name = (
        session.user.get_full_name()
        if session.user else
        (
            session.subject.teacher.user.get_full_name()
            if session.subject.teacher else ''
        )
    )

    ws['A3'] = 'Subject'
    ws['B3'] = session.subject.name

    ws['A4'] = 'Teacher'
    ws['B4'] = teacher_name

    ws['A5'] = 'Date'
    ws['B5'] = session.date.strftime('%d/%m/%Y')

    ws['A6'] = 'Time'
    ws['B6'] = (
        f'{session.start_time.strftime("%H:%M")} - '
        f'{session.end_time.strftime("%H:%M")}'
    )

    # สรุปผล
    total = students.count()
    checked_in = len(attendance_map)

    on_time = sum(
        1 for log in attendance_map.values()
        if log.status == 'on_time'
    )

    late = sum(
        1 for log in attendance_map.values()
        if log.status == 'late'
    )

    absent = max(total - checked_in, 0)

    ws['A8'] = 'Total Students'
    ws['B8'] = total

    ws['C8'] = 'Checked In'
    ws['D8'] = checked_in

    ws['E8'] = 'On Time'
    ws['F8'] = on_time

    ws['G8'] = 'Late'
    ws['H8'] = late

    ws['I8'] = 'Absent'
    ws['J8'] = absent

    # หัวตาราง
    headers = [
        'No.',
        'Student ID',
        'Student Name',
        'Check-in Time',
        'Latitude',
        'Longitude',
        'Status'
    ]

    header_row = 10

    for col, header in enumerate(headers, 1):

        cell = ws.cell(
            row=header_row,
            column=col,
            value=header
        )

        cell.font = Font(bold=True, color='FFFFFF')

        cell.fill = PatternFill(
            start_color='198754',
            end_color='198754',
            fill_type='solid'
        )

        cell.alignment = Alignment(horizontal='center')

    # ข้อมูลนักศึกษา
    for index, student in enumerate(students, 1):

        row = header_row + index

        log = attendance_map.get(student.id)

        if log:

            checkin_time = timezone.localtime(
                log.checkin_time
            ).strftime('%H:%M:%S')

            latitude = (
                log.att_latitude
                if log.att_latitude is not None
                else '-'
            )

            longitude = (
                log.att_longitude
                if log.att_longitude is not None
                else '-'
            )

            status = (
                'On Time'
                if log.status == 'on_time'
                else 'Late'
            )

        else:

            checkin_time = '-'
            latitude = '-'
            longitude = '-'
            status = 'Absent'

        values = [
            index,
            student.student_id,
            student.full_name,
            checkin_time,
            latitude,
            longitude,
            status
        ]

        for col, value in enumerate(values, 1):

            cell = ws.cell(
                row=row,
                column=col,
                value=value
            )

            cell.alignment = Alignment(
                horizontal='center'
                if col in (1, 2, 4, 5, 6, 7)
                else 'left'
            )

    # ปรับความกว้างคอลัมน์
    widths = [8, 18, 30, 20, 18, 18, 15]

    for index, width in enumerate(widths, 1):

        ws.column_dimensions[
            get_column_letter(index)
        ].width = width

    # Freeze Header
    ws.freeze_panes = 'A11'

    # Auto Filter ครบทั้ง 7 คอลัมน์
    ws.auto_filter.ref = (
        f'A10:G{header_row + total}'
    )

    # สร้างไฟล์ Excel ใน Memory
    output = BytesIO()

    wb.save(output)
    output.seek(0)

    filename = (
        f'attendance_{session.id}_'
        f'{session.date.strftime("%Y%m%d")}.xlsx'
    )

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            'application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.sheet'
        )
    )

    response['Content-Disposition'] = (
        f'attachment; filename="{filename}"'
    )

    return response
    
@login_required
def teacher_qr_dashboard(request):

    # ใช้สิทธิ์และเงื่อนไขเจ้าของคาบเรียนจากระบบเดิม
    all_sessions = (
        get_qr_management_sessions(request.user)# อยู่ด้านบน
        .order_by('subject__name', 'date', 'start_time')
    )

    # ตัวเลือก Filter จากข้อมูลที่ครูมีสิทธิ์เข้าถึง
    subjects = (
        Subject.objects.filter(
            classsession__in=all_sessions
        )
        .distinct()
        .order_by('name')
    )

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

    # รับค่าจาก Filter
    subject_id = request.GET.get('subject', '')
    semester = request.GET.get('semester', '')
    year = request.GET.get('year', '')

    sessions = all_sessions

    if subject_id:
        sessions = sessions.filter(subject_id=subject_id)

    if semester:
        sessions = sessions.filter(semester=semester)

    if year:
        if year.isdigit():
            sessions = sessions.filter(year=int(year))
        else:
            year = ''

    # คำนวณสถานะคาบเรียน
    today = timezone.localdate()
    local_now = timezone.localtime()

    for session in sessions:

        if session.date < today:
            session.qr_status = 'ended'
            session.qr_status_label = 'สิ้นสุดแล้ว'
            session.qr_status_color = 'secondary'

        elif session.date > today:
            session.qr_status = 'upcoming'
            session.qr_status_label = 'ยังไม่ถึงวันเรียน'
            session.qr_status_color = 'info'

        elif local_now.time() > session.end_time:
            session.qr_status = 'ended'
            session.qr_status_label = 'สิ้นสุดแล้ว'
            session.qr_status_color = 'secondary'

        else:
            session.qr_status = 'today'
            session.qr_status_label = 'วันนี้'
            session.qr_status_color = 'success'

    context = {
        'subjects': subjects,
        'semesters': semesters,
        'years': years,
        'sessions': sessions,
        'selected_subject': subject_id,
        'selected_semester': semester,
        'selected_year': year,
        'total_sessions': sessions.count(),
    }

    return render(
        request,
        'teacher_qr_dashboard.html',
        context
    )
    
@login_required
@require_GET
def teacher_qr_live_data(request):

    # จำกัดเฉพาะ Session ที่ครูมีสิทธิ์เข้าถึง
    sessions = get_qr_management_sessions(request.user)

    # ใช้ Filter ชุดเดียวกับหน้า QR Dashboard
    subject_id = request.GET.get('subject', '')
    semester = request.GET.get('semester', '')
    year = request.GET.get('year', '')

    if subject_id:
        sessions = sessions.filter(subject_id=subject_id)

    if semester:
        sessions = sessions.filter(semester=semester)

    if year and year.isdigit():
        sessions = sessions.filter(year=int(year))

    session_list = list(
        sessions.values(
            'id',
            'subject_id',
            'semester',
            'year',
        )
    )

    if not session_list:
        return JsonResponse({
            'success': True,
            'counters': {},
        })

    session_ids = [s['id'] for s in session_list]
    subject_ids = list(set(s['subject_id'] for s in session_list))

    # จำนวนผู้ลงทะเบียน แยกตามวิชา / ภาคเรียน / ปีการศึกษา
    enrollment_rows = (
        Enrollment.objects
        .filter(subject_id__in=subject_ids)
        .values('subject_id', 'semester', 'year')
        .annotate(total=Count('student_id', distinct=True))
    )

    enrollment_counts = {
        (
            row['subject_id'],
            row['semester'],
            row['year']
        ): row['total']
        for row in enrollment_rows
    }

    # จำนวนผู้เช็กชื่อ แยกตาม Session
    attendance_rows = (
        AttendanceLog.objects
        .filter(class_session_id__in=session_ids)
        .values('class_session_id')
        .annotate(checked=Count('student_id', distinct=True))
    )

    attendance_counts = {
        row['class_session_id']: row['checked']
        for row in attendance_rows
    }

    counters = {}

    for session in session_list:

        key = (
            session['subject_id'],
            session['semester'],
            session['year'],
        )

        total = enrollment_counts.get(key, 0)
        checked = attendance_counts.get(session['id'], 0)

        # ป้องกันตัวเลขเกินจำนวนผู้ลงทะเบียน
        checked = min(checked, total)

        counters[str(session['id'])] = {
            'total': total,
            'checked': checked,
            'remaining': max(total - checked, 0),
            'rate': round((checked / total) * 100, 1)
                    if total > 0 else 0,
        }

    return JsonResponse({
        'success': True,
        'counters': counters,
    })