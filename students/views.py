import json
from django.contrib import messages
from django.shortcuts import redirect, render

from accounts.decorators import student_required
from academics.models import CollegeSettings
from assessments.services import calculate_student_subject_internal_marks
from attendance.models import AttendanceRecord
from attendance.services import (
    get_student_attendance_summary,
    get_student_weekly_chart_data,
)
from students.models import StudentSubjectEnrollment


def _get_student_profile_or_redirect(request):
    try:
        return request.user.student_profile
    except Exception:
        messages.error(request, 'Your student profile is not configured. Please contact the administrator.')
        return None


@student_required
def student_dashboard_view(request):
    """Personalized Student Dashboard with live attendance stats, weekly Chart.js data, and subject breakdown."""
    student = _get_student_profile_or_redirect(request)
    if not student:
        return redirect('accounts:login')

    settings_obj = CollegeSettings.get_settings()
    summary = get_student_attendance_summary(student, settings_obj=settings_obj)
    weekly_data = get_student_weekly_chart_data(student)

    recent_records = (
        AttendanceRecord.objects.filter(student=student)
        .select_related('attendance_session__subject', 'marked_by')
        .order_by('-attendance_session__session_date', '-attendance_session__session_number')[:10]
    )

    chart_payload = {
        'weekly': weekly_data,
        'overall': {
            'attended': summary['total_attended'],
            'absent': summary['total_absent'],
            'percentage': float(summary['overall_percentage']) if summary['overall_percentage'] is not None else 0.0,
        },
        'subjects': {
            'labels': [r['subject'].subject_code for r in summary['subject_rows']],
            'percentages': [
                float(r['percentage']) if r['percentage'] is not None else 0.0
                for r in summary['subject_rows']
            ],
        },
    }

    return render(
        request,
        'students/dashboard.html',
        {
            'student': student,
            'summary': summary,
            'weekly_data': weekly_data,
            'recent_records': recent_records,
            'settings_obj': settings_obj,
            'chart_payload_json': json.dumps(chart_payload),
        },
    )


@student_required
def student_profile_view(request):
    """Read-only Student Profile page showing only the logged-in student's own information."""
    student = _get_student_profile_or_redirect(request)
    if not student:
        return redirect('accounts:login')

    enrollments = (
        StudentSubjectEnrollment.objects.filter(
            student=student,
            enrollment_status=StudentSubjectEnrollment.Status.ACTIVE,
        )
        .select_related('subject__department', 'academic_class')
        .order_by('subject__subject_code')
    )

    return render(
        request,
        'students/profile.html',
        {
            'student': student,
            'enrollments': enrollments,
        },
    )


@student_required
def student_attendance_view(request):
    """Detailed Attendance Dashboard with subject selector, weekly chart, and daily history."""
    student = _get_student_profile_or_redirect(request)
    if not student:
        return redirect('accounts:login')

    settings_obj = CollegeSettings.get_settings()
    summary = get_student_attendance_summary(student, settings_obj=settings_obj)

    selected_subject_id = request.GET.get('subject_id', '').strip()
    status_filter = request.GET.get('status', '').strip()
    valid_subject_id = int(selected_subject_id) if selected_subject_id.isdigit() else None

    weekly_data = get_student_weekly_chart_data(student, subject_id=valid_subject_id)

    history_qs = (
        AttendanceRecord.objects.filter(student=student)
        .select_related('attendance_session__subject', 'attendance_session__academic_class', 'marked_by')
        .order_by('-attendance_session__session_date', '-attendance_session__session_number')
    )
    if valid_subject_id:
        history_qs = history_qs.filter(attendance_session__subject_id=valid_subject_id)
    if status_filter in (AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.ABSENT):
        history_qs = history_qs.filter(attendance_status=status_filter)

    chart_payload = {
        'weekly': weekly_data,
        'overall': {
            'attended': summary['total_attended'],
            'absent': summary['total_absent'],
            'percentage': float(summary['overall_percentage']) if summary['overall_percentage'] is not None else 0.0,
        },
    }

    return render(
        request,
        'students/attendance.html',
        {
            'student': student,
            'summary': summary,
            'weekly_data': weekly_data,
            'history_records': history_qs[:150],
            'selected_subject_id': selected_subject_id,
            'status_filter': status_filter,
            'settings_obj': settings_obj,
            'chart_payload_json': json.dumps(chart_payload),
        },
    )


@student_required
def student_internal_marks_view(request):
    """
    Separate 'Internal Marks' tab displaying ONLY published marks for every subject
    registered to the student, supporting dynamic configurable assessment columns.
    """
    student = _get_student_profile_or_redirect(request)
    if not student:
        return redirect('accounts:login')

    enrollments = (
        StudentSubjectEnrollment.objects.filter(
            student=student,
            enrollment_status=StudentSubjectEnrollment.Status.ACTIVE,
        )
        .select_related('subject__department', 'academic_class')
        .order_by('subject__subject_code')
    )

    subject_marks_list = []
    # Collect unified ordered assessment column names across registered subjects for summary table
    dynamic_columns = []
    seen_col_names = set()

    total_final_earned = 0
    total_final_max = 0
    published_subjects_count = 0

    for enrollment in enrollments:
        calc = calculate_student_subject_internal_marks(
            student=student,
            subject=enrollment.subject,
            published_only=True,
        )
        # Build quick lookup by assessment_name for the unified matrix table
        by_name = {}
        for item in calc['assessments']:
            col_name = item['assessment'].assessment_name
            if col_name not in seen_col_names:
                seen_col_names.add(col_name)
                dynamic_columns.append(col_name)
            by_name[col_name] = item

        calc['by_name'] = by_name
        subject_marks_list.append(calc)

        if calc['final_marks'] is not None:
            total_final_earned += calc['final_marks']
            total_final_max += calc['maximum_internal_marks']
            published_subjects_count += 1

    # Also build ordered cell list per row matching dynamic_columns for clean template rendering
    for calc in subject_marks_list:
        calc['ordered_cells'] = [calc['by_name'].get(col) for col in dynamic_columns]

    overall_marks_pct = None
    if total_final_max > 0:
        overall_marks_pct = round((total_final_earned / total_final_max) * 100, 2)

    return render(
        request,
        'students/internal_marks.html',
        {
            'student': student,
            'subject_marks_list': subject_marks_list,
            'dynamic_columns': dynamic_columns,
            'total_final_earned': total_final_earned,
            'total_final_max': total_final_max,
            'published_subjects_count': published_subjects_count,
            'overall_marks_pct': overall_marks_pct,
        },
    )
