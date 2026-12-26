
from collections import defaultdict

from django.db.models import Count, Q
from django.utils import timezone
from django.utils.dateparse import parse_date

from qrcheck.models import (
    Student,
    UserProfile,
    Subject,
    ClassSession,
    Enrollment,
    AttendanceLog,
)


def build_director_dashboard(params):

    today = timezone.localdate()

    # -------------------------------------------------
    # 1. FILTERS
    # -------------------------------------------------

    selected_semester = params.get('semester', '').strip()
    selected_year = params.get('year', '').strip()

    start_date_raw = params.get('start_date', '').strip()
    end_date_raw = params.get('end_date', '').strip()

    start_date = parse_date(start_date_raw) if start_date_raw else None
    end_date = parse_date(end_date_raw) if end_date_raw else None

    filter_errors = []

    if start_date_raw and not start_date:
        filter_errors.append('วันที่เริ่มต้นไม่ถูกต้อง')

    if end_date_raw and not end_date:
        filter_errors.append('วันที่สิ้นสุดไม่ถูกต้อง')

    if start_date and end_date and start_date > end_date:
        filter_errors.append('วันที่เริ่มต้นต้องไม่เกินวันที่สิ้นสุด')
        start_date = None
        end_date = None

    # -------------------------------------------------
    # 2. GENERAL INFORMATION
    # -------------------------------------------------

    total_students = Student.objects.count()

    total_teachers = UserProfile.objects.filter(
        role='teacher'
    ).count()

    total_subjects = Subject.objects.count()

    # -------------------------------------------------
    # 3. SESSION FILTER
    # -------------------------------------------------

    session_qs = ClassSession.objects.select_related(
        'subject',
        'subject__teacher',
        'subject__teacher__user',
        'classroom',
    )

    if selected_semester:
        session_qs = session_qs.filter(
            semester=selected_semester
        )

    if selected_year.isdigit():
        session_qs = session_qs.filter(
            year=int(selected_year)
        )

    if start_date:
        session_qs = session_qs.filter(
            date__gte=start_date
        )

    if end_date:
        session_qs = session_qs.filter(
            date__lte=end_date
        )

    session_rows = list(
        session_qs.values(
            'id',
            'subject_id',
            'subject__code',
            'subject__name',
            
            'user_id',
            'user__first_name',
            'user__last_name',
            'user__username',

            'subject__teacher_id',
            'subject__teacher__user__first_name',
            'subject__teacher__user__last_name',
            'subject__teacher__user__username',
            'semester',
            'year',
            'date',
        ).order_by('date', 'id')
    )

    session_ids = [s['id'] for s in session_rows]

    subject_ids = list({
        s['subject_id'] for s in session_rows
    })

    # -------------------------------------------------
    # 4. ENROLLMENT COUNTS
    # Count distinct students per subject/semester/year
    # -------------------------------------------------

    enrollment_rows = (
        Enrollment.objects
        .filter(subject_id__in=subject_ids)
        .values('subject_id', 'semester', 'year')
        .annotate(
            total=Count('student_id', distinct=True)
        )
    )

    enrollment_counts = {
        (
            row['subject_id'],
            row['semester'],
            row['year']
        ): row['total']
        for row in enrollment_rows
    }

    # -------------------------------------------------
    # 5. ATTENDANCE COUNTS PER SESSION
    # -------------------------------------------------

    attendance_rows = (
        AttendanceLog.objects
        .filter(class_session_id__in=session_ids)
        .values('class_session_id')
        .annotate(
            checked=Count('student_id', distinct=True),

            on_time=Count(
                'student_id',
                filter=Q(status='on_time'),
                distinct=True
            ),

            late=Count(
                'student_id',
                filter=Q(status='late'),
                distinct=True
            ),
        )
    )

    attendance_counts = {
        row['class_session_id']: row
        for row in attendance_rows
    }
    
    # -------------------------------------------------
    # 6. AGGREGATE
    # -------------------------------------------------

    total_sessions = len(session_rows)

    expected_total = 0
    checked_total = 0
    on_time_total = 0
    late_total = 0

    subject_stats = defaultdict(lambda: {
        'code': '',
        'name': '',
        'sessions': 0,
        'expected': 0,
        'checked': 0,
        'on_time': 0,
        'late': 0,
    })

    teacher_stats = defaultdict(lambda: {
        'name': '',
        'sessions': 0,
        'subjects': set(),
        'sessions_checked': 0,
    })

    today_stats = {
        'sessions': 0,
        'checked_sessions': 0,
        'expected': 0,
        'checked': 0,
    }

    for session in session_rows:

        enrollment_key = (
            session['subject_id'],
            session['semester'],
            session['year'],
        )

        expected = enrollment_counts.get(
            enrollment_key, 0
        )

        attendance = attendance_counts.get(
            session['id'], {}
        )

        raw_checked = attendance.get('checked', 0)

        # Count only up to the number of enrolled students
        checked = min(raw_checked, expected)

        on_time = min(
            attendance.get('on_time', 0),
            checked
        )

        late = min(
            attendance.get('late', 0),
            max(checked - on_time, 0)
        )

        expected_total += expected
        checked_total += checked
        on_time_total += on_time
        late_total += late

        # Subject summary
        subject_key = session['subject_id']
        subject = subject_stats[subject_key]

        subject['code'] = session['subject__code']
        subject['name'] = session['subject__name']
        subject['sessions'] += 1
        subject['expected'] += expected
        subject['checked'] += checked
        subject['on_time'] += on_time
        subject['late'] += late

        # Teacher summary
        teacher_id = session['subject__teacher_id']

        if teacher_id:

            teacher = teacher_stats[teacher_id]

            first_name = (
                session['subject__teacher__user__first_name']
                or ''
            )

            last_name = (
                session['subject__teacher__user__last_name']
                or ''
            )

            username = (
                session['subject__teacher__user__username']
                or ''
            )

            teacher['name'] = (
                f'{first_name} {last_name}'.strip()
                or username
            )

            teacher['sessions'] += 1
            teacher['subjects'].add(subject_key)

            if raw_checked > 0:
                teacher['sessions_checked'] += 1

        # Today's summary (respects selected filters)
        if session['date'] == today:

            today_stats['sessions'] += 1
            today_stats['expected'] += expected
            today_stats['checked'] += checked

            if raw_checked > 0:
                today_stats['checked_sessions'] += 1
    # important################################################           
    monthly_report = build_monthly_analytics(session_rows)
    attendance_ranking = build_attendance_ranking(session_rows)
    teacher_performance = build_teacher_performance(session_rows)

    # -------------------------------------------------
    # 7. FINAL STATISTICS
    # -------------------------------------------------

    absent_total = max(
        expected_total - checked_total, 0
    )

    attendance_rate = (
        round(checked_total / expected_total * 100, 1)
        if expected_total else 0
    )

    late_rate = (
        round(late_total / expected_total * 100, 1)
        if expected_total else 0
    )

    absent_rate = (
        round(absent_total / expected_total * 100, 1)
        if expected_total else 0
    )

    subject_report = []

    for subject in subject_stats.values():

        expected = subject['expected']
        checked = subject['checked']

        subject['absent'] = max(
            expected - checked, 0
        )

        subject['rate'] = (
            round(checked / expected * 100, 1)
            if expected else 0
        )

        subject_report.append(subject)

    # Sort low attendance first for management attention
    subject_report.sort(
        key=lambda x: x['rate']
    )

    teacher_report = []

    for teacher in teacher_stats.values():

        teacher['subject_count'] = len(
            teacher['subjects']
        )

        teacher_report.append({
            'name': teacher['name'],
            'sessions': teacher['sessions'],
            'subject_count': teacher['subject_count'],
            'sessions_checked': teacher['sessions_checked'],
            'sessions_pending': max(
                teacher['sessions'] - teacher['sessions_checked'],
                0
            ),
        })

    teacher_report.sort(
        key=lambda x: x['sessions'],
        reverse=True
    )

    # -------------------------------------------------
    # 8. FILTER OPTIONS
    # -------------------------------------------------

    semesters = (
        ClassSession.objects
        .exclude(semester__isnull=True)
        .exclude(semester='')
        .values_list('semester', flat=True)
        .distinct()
        .order_by('semester')
    )

    years = (
        ClassSession.objects
        .exclude(year__isnull=True)
        .values_list('year', flat=True)
        .distinct()
        .order_by('-year')
    )

    # -------------------------------------------------
    # 9. RETURN DATA
    # -------------------------------------------------
    today_stats['pending_sessions'] = max(
    today_stats['sessions'] - today_stats['checked_sessions'],
    0
    )
    return {
        'today': today,
        'monthly_report': monthly_report,
        'top_subjects': attendance_ranking['top_subjects'],
        'bottom_subjects': attendance_ranking['bottom_subjects'],
        
        'teacher_performance': teacher_performance,

        'total_students': total_students,
        'total_teachers': total_teachers,
        'total_subjects': total_subjects,
        'total_sessions': total_sessions,

        'expected_total': expected_total,
        'checked_total': checked_total,
        'on_time_total': on_time_total,
        'late_total': late_total,
        'absent_total': absent_total,

        'attendance_rate': attendance_rate,
        'late_rate': late_rate,
        'absent_rate': absent_rate,

        'today_stats': today_stats,

        'subject_report': subject_report,
        'teacher_report': teacher_report,

        'semesters': semesters,
        'years': years,

        'selected_semester': selected_semester,
        'selected_year': selected_year,
        'selected_start_date': start_date_raw,
        'selected_end_date': end_date_raw,

        'filter_errors': filter_errors,
    }
    
def build_monthly_analytics(session_rows):
    """
    สรุปสถิติการเข้าเรียนรายเดือนจาก ClassSession,
    Enrollment และ AttendanceLog
    """

    from collections import defaultdict

    session_rows = list(session_rows)

    if not session_rows:
        return []

    session_ids = [row['id'] for row in session_rows]
    subject_ids = list({
        row['subject_id'] for row in session_rows
    })

    # 1. จำนวนผู้เรียนที่ลงทะเบียน แยกตามรายวิชา/ภาคเรียน/ปี
    enrollment_rows = (
        Enrollment.objects
        .filter(subject_id__in=subject_ids)
        .values('subject_id', 'semester', 'year')
        .annotate(total=Count('student_id', distinct=True))
    )

    enrollment_map = {
        (
            row['subject_id'],
            row['semester'],
            row['year']
        ): row['total']
        for row in enrollment_rows
    }

    # 2. จำนวนผู้เรียนที่เช็กชื่อ แยกตาม Session
    attendance_rows = (
        AttendanceLog.objects
        .filter(class_session_id__in=session_ids)
        .values('class_session_id')
        .annotate(total=Count('student_id', distinct=True))
    )

    attendance_map = {
        row['class_session_id']: row['total']
        for row in attendance_rows
    }

    # 3. รวมข้อมูลรายเดือน
    monthly = defaultdict(lambda: {
        'sessions': 0,
        'expected': 0,
        'checked': 0,
        'absent': 0,
    })

    for session in session_rows:

        session_date = session['date']
        month_key = session_date.strftime('%Y-%m')

        enrollment_key = (
            session['subject_id'],
            session['semester'],
            session['year']
        )

        expected = enrollment_map.get(enrollment_key, 0)

        checked = min(
            attendance_map.get(session['id'], 0),
            expected
        )

        absent = max(expected - checked, 0)

        monthly[month_key]['sessions'] += 1
        monthly[month_key]['expected'] += expected
        monthly[month_key]['checked'] += checked
        monthly[month_key]['absent'] += absent

    # 4. จัดรูปแบบข้อมูลสำหรับกราฟ
    result = []

    for month_key in sorted(monthly.keys()):

        item = monthly[month_key]

        rate = (
            round(item['checked'] / item['expected'] * 100, 2)
            if item['expected'] > 0 else 0
        )

        result.append({
            'month': month_key,
            'label': month_key[5:7] + '/' + month_key[:4],
            'sessions': item['sessions'],
            'expected': item['expected'],
            'checked': item['checked'],
            'absent': item['absent'],
            'rate': rate,
        })

    return result
def build_attendance_ranking(session_rows):
    """
    จัดอันดับรายวิชาตามอัตราการเข้าเรียน
    ใช้เฉพาะ Session ที่อยู่ในตัวกรองปัจจุบัน
    """

    from collections import defaultdict

    session_rows = list(session_rows)

    if not session_rows:
        return {
            'top_subjects': [],
            'bottom_subjects': [],
        }

    session_ids = [row['id'] for row in session_rows]
    subject_ids = list({
        row['subject_id'] for row in session_rows
    })

    # จำนวนผู้ลงทะเบียนแยกตามรายวิชา / ภาคเรียน / ปี
    enrollment_rows = (
        Enrollment.objects
        .filter(subject_id__in=subject_ids)
        .values('subject_id', 'semester', 'year')
        .annotate(total=Count('student_id', distinct=True))
    )

    enrollment_map = {
        (
            row['subject_id'],
            row['semester'],
            row['year']
        ): row['total']
        for row in enrollment_rows
    }

    # จำนวนผู้เช็กชื่อแยกตาม Session
    attendance_rows = (
        AttendanceLog.objects
        .filter(class_session_id__in=session_ids)
        .values('class_session_id')
        .annotate(total=Count('student_id', distinct=True))
    )

    attendance_map = {
        row['class_session_id']: row['total']
        for row in attendance_rows
    }

    # รวมข้อมูลตามรายวิชา
    subjects = defaultdict(lambda: {
        'subject_id': None,
        'code': '',
        'name': '',
        'teacher': '',
        'sessions': 0,
        'expected': 0,
        'checked': 0,
        'absent': 0,
    })

    for session in session_rows:

        subject_id = session['subject_id']

        item = subjects[subject_id]

        item['subject_id'] = subject_id
        item['code'] = session.get('subject__code') or ''
        item['name'] = session.get('subject__name') or ''

        first_name = (
            session.get('subject__teacher__user__first_name') or ''
        )
        last_name = (
            session.get('subject__teacher__user__last_name') or ''
        )
        username = (
            session.get('subject__teacher__user__username') or ''
        )

        item['teacher'] = (
            f'{first_name} {last_name}'.strip() or username or '-'
        )

        enrollment_key = (
            subject_id,
            session.get('semester'),
            session.get('year')
        )

        expected = enrollment_map.get(enrollment_key, 0)

        checked = min(
            attendance_map.get(session['id'], 0),
            expected
        )

        item['sessions'] += 1
        item['expected'] += expected
        item['checked'] += checked
        item['absent'] += max(expected - checked, 0)

    # คำนวณอัตราการเข้าเรียน
    ranking = []

    for item in subjects.values():

        if item['expected'] <= 0:
            continue

        item['rate'] = round(
            item['checked'] / item['expected'] * 100,
            2
        )

        ranking.append(item)

    # เรียงตามอัตราการเข้าเรียน
    top_subjects = sorted(
        ranking,
        key=lambda x: (-x['rate'], x['name'])
    )[:5]

    bottom_subjects = sorted(
        ranking,
        key=lambda x: (x['rate'], x['name'])
    )[:5]

    return {
        'top_subjects': top_subjects,
        'bottom_subjects': bottom_subjects,
    }
    
def build_teacher_performance(session_rows):
    """
    วิเคราะห์ภาระงานและสถิติการเช็กชื่อของครู
    ตาม Session ที่ผ่านตัวกรองของ Director Dashboard
    """

    from collections import defaultdict

    session_rows = list(session_rows)

    if not session_rows:
        return []

    session_ids = [row['id'] for row in session_rows]
    subject_ids = list({
        row['subject_id'] for row in session_rows
    })

    # 1. จำนวนผู้ลงทะเบียนแยกตามรายวิชา / ภาคเรียน / ปี
    enrollment_rows = (
        Enrollment.objects
        .filter(subject_id__in=subject_ids)
        .values('subject_id', 'semester', 'year')
        .annotate(total=Count('student_id', distinct=True))
    )

    enrollment_map = {
        (
            row['subject_id'],
            row['semester'],
            row['year']
        ): row['total']
        for row in enrollment_rows
    }

    # 2. จำนวนผู้เช็กชื่อแยกตาม Session
    attendance_rows = (
        AttendanceLog.objects
        .filter(class_session_id__in=session_ids)
        .values('class_session_id')
        .annotate(total=Count('student_id', distinct=True))
    )

    attendance_map = {
        row['class_session_id']: row['total']
        for row in attendance_rows
    }

    # 3. รวมข้อมูลตามครูผู้สอน
    teachers = defaultdict(lambda: {
        'teacher_key': None,
        'name': '',
        'username': '',
        'sessions': 0,
        'subjects': set(),
        'expected': 0,
        'checked': 0,
        'absent': 0,
        'sessions_with_checkin': 0,
        'sessions_without_checkin': 0,
    })

    for session in session_rows:

        # ใช้ ClassSession.user ก่อน
        teacher_id = session.get('user_id')

        first_name = session.get('user__first_name') or ''
        last_name = session.get('user__last_name') or ''
        username = session.get('user__username') or ''

        # หากไม่มี ClassSession.user ให้ใช้ Subject.teacher
        if not teacher_id:

            teacher_id = session.get('subject__teacher_id')

            first_name = (
                session.get('subject__teacher__user__first_name') or ''
            )
            last_name = (
                session.get('subject__teacher__user__last_name') or ''
            )
            username = (
                session.get('subject__teacher__user__username') or ''
            )

            teacher_key = (
                ('profile', teacher_id)
                if teacher_id else ('unassigned', 0)
            )

        else:
            teacher_key = ('user', teacher_id)

        item = teachers[teacher_key]
        item['teacher_key'] = str(teacher_key)

        full_name = f'{first_name} {last_name}'.strip()

        if full_name:
            item['name'] = full_name
        elif username:
            item['name'] = username
        elif not item['name']:
            item['name'] = 'ยังไม่กำหนดครูผู้สอน'

        item['username'] = username

        # จำนวน Session และรายวิชา
        item['sessions'] += 1
        item['subjects'].add(session['subject_id'])

        # จำนวนผู้เรียนที่ลงทะเบียน
        enrollment_key = (
            session['subject_id'],
            session.get('semester'),
            session.get('year')
        )

        expected = enrollment_map.get(enrollment_key, 0)

        # จำนวนผู้เรียนที่เช็กชื่อ
        checked = min(
            attendance_map.get(session['id'], 0),
            expected
        )

        item['expected'] += expected
        item['checked'] += checked
        item['absent'] += max(expected - checked, 0)

        if attendance_map.get(session['id'], 0) > 0:
            item['sessions_with_checkin'] += 1
        else:
            item['sessions_without_checkin'] += 1

    # 4. สรุปผลและคำนวณเปอร์เซ็นต์
    result = []

    for item in teachers.values():

        item['subject_count'] = len(item['subjects'])
        item['subjects'] = item['subject_count']

        item['attendance_rate'] = (
            round(item['checked'] / item['expected'] * 100, 2)
            if item['expected'] > 0 else 0
        )

        item['checkin_session_rate'] = (
            round(
                item['sessions_with_checkin'] /
                item['sessions'] * 100,
                2
            )
            if item['sessions'] > 0 else 0
        )

        result.append(item)

    # เรียงตามจำนวน Session จากมากไปน้อย
    result.sort(
        key=lambda x: (
            -x['sessions'],
            -x['attendance_rate'],
            x['name']
        )
    )

    return result