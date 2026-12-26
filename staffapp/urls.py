from django.urls import path, include
from staffapp import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [

    path('staff/dashboard/', views.staff_dashboard, name='staff_dashboard'),
    #
    path('staff/location/', views.location_view, name='location'),
    path("locations/delete/<int:locationid>/", views.delete_location, name="delete_location"),
    #
    path('staff/building/', views.building_view, name='building'),
    path("buildings/delete/<int:buildingid>/", views.delete_building, name="delete_building"),
    #
    path('staff/classroom/', views.classroom_view, name='classroom'),
    path("classrooms/delete/<int:classroomid>/", views.delete_classroom, name="delete_classroom"),
    #
    path('staff/department/', views.department_view, name='department'),
    path("departments/delete/<int:departmentid>/", views.delete_department, name="delete_department"),
    #  subject Management
    path('staff/subjects/', views.subject_list, name='subject_list'),
    path('staff/subjects/add/', views.subject_add, name='subject_add'),
    path('staff/subjects/edit/<int:pk>/', views.subject_edit, name='subject_edit'),
    path('staff/subjects/delete/<int:pk>/', views.subject_delete, name='subject_delete'),
    
    # employee Management
    path('employees/', views.employee_list, name='employee_list'),
    path('employees/add/', views.employee_add, name='employee_add'),
    path('employees/edit/<int:pk>/', views.employee_edit, name='employee_edit'),
    path(
        'employees/toggle/<int:pk>/',
        views.employee_toggle_active,
        name='employee_toggle_active'
    ),
    # Student Management
    path('students/', views.student_list, name='student_list'),
    path('students/add/', views.student_add, name='student_add'),
    path('students/edit/<int:pk>/', views.student_edit, name='student_edit'),
    path('students/delete/<int:pk>/', views.student_delete, name='student_delete'),
    #
    # Schedule Management
    path('schedules/', views.schedule_list, name='schedule_list'),
    path('schedules/add/', views.schedule_add, name='schedule_add'),
    path('schedules/edit/<int:pk>/', views.schedule_edit, name='schedule_edit'),
    path('schedules/delete/<int:pk>/', views.schedule_delete, name='schedule_delete'),
    # Enrollment Management

    path('enrollments/', views.enrollment_list, name='enrollment_list'),
    path('enrollments/add/', views.enrollment_add, name='enrollment_add'),
    path('enrollments/edit/<int:pk>/', views.enrollment_edit, name='enrollment_edit'),
    path('enrollments/delete/<int:pk>/', views.enrollment_delete, name='enrollment_delete'),
  
    path(
    'staff/generate-sessions/',
    views.staff_generate_sessions,
    name='staff_generate_sessions'
    ),
    path(
        'staff/qr-management/',
        views.staff_qr_management,
        name='staff_qr_management'
    ),
    path(
        'staff/qr-management/session/<int:pk>/edit/',
        views.staff_session_edit,
        name='staff_session_edit'
    ),
    path(
        'staff/qr-management/session/<int:pk>/delete/',
        views.staff_session_delete,
        name='staff_session_delete'
    ),
    
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)