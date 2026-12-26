from django.urls import path, include
from . import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [

    path('', views.main_view, name='main'),
	path('login', views.login_view, name='login'),
    
    path('logout', views.logout_view, name='logout'),
    path('signup/', views.signup_view, name='signup'),
    path('staff/staff_login/', views.staff_login_view, name='staff_login'),
    path('teacher_main/', views.teacher_main_view, name='teacher_main'),
    
    path('qrcreate/', views.qrcreate_view, name='qrcreate'),
    
    path('scan/<str:token>/', views.scan_qr, name='scan_qr'),# scan by student # use only 
   
       
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)