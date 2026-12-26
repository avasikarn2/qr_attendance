from django.urls import path, include
from . import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
     # teacher
    path('get-classrooms/', views.get_classrooms, name='get_classrooms'),
   
    # Teacher Dashboard
    path(
        'teacher/dashboard/',
        views.teacher_dashboard,
        name='teacher_dashboard'
    ),

    # Real-time monitoring Attendance Data
    path(
        'teacher/dashboard/data/<int:session_id>/',
        views.teacher_dashboard_data,
        name='teacher_dashboard_data'
    ),
    # Real-time monitoring Attendance Data
    path(
        'teacher/dashboard/export/<int:session_id>/',
        views.export_attendance_excel,
        name='export_attendance_excel'
    ),
    # use in classroom attendance report
    path(
        'teacher/attendance-report/',
        views.attendance_report,
        name='attendance_report'
    ),
    #use in classroom attendance report
    path(
        'teacher/attendance-report/excel/',
        views.attendance_report_excel,
        name='attendance_report_excel'
    ),
    #
    path(
    'teacher/qr-dashboard/',
    views.teacher_qr_dashboard,
    name='teacher_qr_dashboard'
    ),
    #
    path(
    'teacher/qr-dashboard/live-data/',
    views.teacher_qr_live_data,
    name='teacher_qr_live_data'
    ),
    
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)