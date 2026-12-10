"""Root URL configuration for Attendance Tracker and Internal Marks Management System."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('', include('accounts.urls')),
    path('admin-panel/', include('academics.urls')),
    path('student/', include('students.urls')),
    path('staff/', include('staff.urls')),
    path('attendance/', include('attendance.urls')),
    path('assessments/', include('assessments.urls')),
    path('reports/', include('reports.urls')),
]
