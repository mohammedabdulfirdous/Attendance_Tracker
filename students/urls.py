from django.urls import path
from students import views

app_name = 'students'

urlpatterns = [
    path('dashboard/', views.student_dashboard_view, name='dashboard'),
    path('profile/', views.student_profile_view, name='profile'),
    path('attendance/', views.student_attendance_view, name='attendance'),
    path('marks/', views.student_internal_marks_view, name='internal_marks'),
]
