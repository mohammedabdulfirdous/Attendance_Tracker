from django.urls import path
from attendance import views

app_name = 'attendance'

urlpatterns = [
    path('manage/', views.attendance_manage_view, name='manage'),
    path('session/<int:pk>/edit/', views.attendance_edit_session_view, name='edit_session'),
]
