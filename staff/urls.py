from django.urls import path
from staff import views

app_name = 'staff'

urlpatterns = [
    path('dashboard/', views.staff_dashboard_view, name='dashboard'),
    path('class-incharge/', views.class_incharge_dashboard_view, name='class_incharge'),
    path('subject-handler/', views.subject_handler_dashboard_view, name='subject_handler'),
]
