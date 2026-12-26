from django.urls import path, include
from . import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [

   path('director/dashboard/', views.director_dashboard, name='director_dashboard'),
   
   path('director/export/excel/', views.director_export_excel, name='director_export_excel'),

   path('director/export/pdf/', views.director_export_pdf, name='director_export_pdf'),
   
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)