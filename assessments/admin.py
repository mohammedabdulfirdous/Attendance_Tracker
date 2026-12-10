from django.contrib import admin
from assessments.models import Assessment, InternalMark, MarkChangeHistory


@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = (
        'subject',
        'assessment_name',
        'assessment_type',
        'maximum_marks',
        'weightage_percentage',
        'contributes_to_final',
        'publication_status',
    )
    list_filter = ('assessment_type', 'publication_status', 'contributes_to_final', 'subject__department')


@admin.register(InternalMark)
class InternalMarkAdmin(admin.ModelAdmin):
    list_display = (
        'student',
        'subject',
        'assessment',
        'marks_obtained',
        'publication_status',
        'entered_by',
        'updated_at',
    )
    list_filter = ('publication_status', 'subject', 'assessment')
    search_fields = ('student__student_id', 'student__full_name')


@admin.register(MarkChangeHistory)
class MarkChangeHistoryAdmin(admin.ModelAdmin):
    list_display = ('internal_mark', 'previous_marks', 'updated_marks', 'changed_by', 'changed_at')
    readonly_fields = ('changed_at',)
