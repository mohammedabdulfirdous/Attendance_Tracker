from django.contrib import admin
from academics.models import AcademicClass, AuditLog, CollegeSettings, Department, Subject


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('department_code', 'department_name')
    search_fields = ('department_code', 'department_name')


@admin.register(AcademicClass)
class AcademicClassAdmin(admin.ModelAdmin):
    list_display = ('department', 'year_of_study', 'section', 'semester', 'academic_year', 'is_active')
    list_filter = ('department', 'year_of_study', 'semester', 'academic_year', 'is_active')


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = (
        'subject_code',
        'subject_name',
        'department',
        'semester',
        'maximum_internal_marks',
        'calculation_method',
        'is_active',
    )
    list_filter = ('department', 'semester', 'calculation_method', 'is_active')
    search_fields = ('subject_code', 'subject_name')


@admin.register(CollegeSettings)
class CollegeSettingsAdmin(admin.ModelAdmin):
    list_display = (
        'college_name',
        'academic_year',
        'minimum_attendance_percentage',
        'warning_attendance_percentage',
        'default_final_internal_maximum',
        'updated_at',
    )


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'user', 'action', 'affected_model', 'affected_record_id')
    list_filter = ('action', 'affected_model')
    search_fields = ('description', 'user__username')
    readonly_fields = ('timestamp',)
