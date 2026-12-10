from django.contrib import admin
from staff.models import ClassInchargeAssignment, StaffProfile, SubjectHandlerAssignment


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ('staff_id', 'full_name', 'department', 'designation', 'can_edit_published_marks')
    list_filter = ('department', 'designation', 'can_edit_published_marks')
    search_fields = ('staff_id', 'full_name', 'registered_email')


@admin.register(ClassInchargeAssignment)
class ClassInchargeAssignmentAdmin(admin.ModelAdmin):
    list_display = ('staff', 'academic_class', 'academic_year', 'is_active', 'assigned_by', 'assigned_at')
    list_filter = ('is_active', 'academic_year', 'academic_class__department')


@admin.register(SubjectHandlerAssignment)
class SubjectHandlerAssignmentAdmin(admin.ModelAdmin):
    list_display = ('staff', 'subject', 'academic_class', 'academic_year', 'is_active', 'assigned_at')
    list_filter = ('is_active', 'academic_year', 'subject__department')
