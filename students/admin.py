from django.contrib import admin
from students.models import StudentProfile, StudentSubjectEnrollment


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = (
        'student_id',
        'full_name',
        'department',
        'year_of_study',
        'section',
        'semester',
        'academic_year',
    )
    list_filter = ('department', 'year_of_study', 'section', 'semester', 'academic_year')
    search_fields = ('student_id', 'full_name', 'registered_email')


@admin.register(StudentSubjectEnrollment)
class StudentSubjectEnrollmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'subject', 'academic_class', 'academic_year', 'enrollment_status')
    list_filter = ('enrollment_status', 'academic_year', 'subject__department')
    search_fields = ('student__student_id', 'student__full_name', 'subject__subject_code')
