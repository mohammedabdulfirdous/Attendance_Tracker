from django.contrib import admin
from attendance.models import AttendanceRecord, AttendanceSession


@admin.register(AttendanceSession)
class AttendanceSessionAdmin(admin.ModelAdmin):
    list_display = ('subject', 'academic_class', 'session_date', 'session_number', 'created_by', 'created_at')
    list_filter = ('session_date', 'subject__department', 'academic_class')


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ('attendance_session', 'student', 'attendance_status', 'marked_by', 'updated_at')
    list_filter = ('attendance_status', 'attendance_session__session_date')
    search_fields = ('student__student_id', 'student__full_name')
