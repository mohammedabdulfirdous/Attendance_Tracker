from django.urls import path
from reports import views

app_name = 'reports'

urlpatterns = [
    path('admin/', views.admin_reports_view, name='admin_reports'),
    path('staff/', views.staff_reports_view, name='staff_reports'),
]
