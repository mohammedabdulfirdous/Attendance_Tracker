import csv
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import staff_required
from academics.models import CollegeSettings, Subject
from attendance.services import get_class_attendance_table, get_daily_class_summary
from staff.models import ClassInchargeAssignment, SubjectHandlerAssignment
from students.models import StudentProfile, StudentSubjectEnrollment


def _get_staff_profile_or_redirect(request):
    try:
        return request.user.staff_profile
    except Exception:
        messages.error(request, 'Your staff profile is not configured. Please contact the administrator.')
        return None


@staff_required
def staff_dashboard_view(request):
    """Unified Staff Dashboard showing only responsibilities assigned to this staff member."""
    staff_profile = _get_staff_profile_or_redirect(request)
    if not staff_profile:
        return redirect('accounts:login')

    ci_assignments = list(
        ClassInchargeAssignment.objects.filter(staff=staff_profile, is_active=True)
        .select_related('academic_class__department')
        .order_by('-academic_year')
    )
    sh_assignments = list(
        SubjectHandlerAssignment.objects.filter(staff=staff_profile, is_active=True)
        .select_related('subject__department', 'academic_class__department')
        .order_by('subject__subject_code')
    )

    settings_obj = CollegeSettings.get_settings()
    ci_summaries = []
    for assign in ci_assignments:
        table_data = get_class_attendance_table(assign.academic_class, settings_obj=settings_obj)
        ci_summaries.append({'assignment': assign, 'summary': table_data})

    sh_summaries = []
    for assign in sh_assignments:
        student_count = StudentSubjectEnrollment.objects.filter(
            subject=assign.subject,
            academic_class=assign.academic_class,
            enrollment_status=StudentSubjectEnrollment.Status.ACTIVE,
        ).count()
        assessment_count = assign.subject.assessments.count()
        sh_summaries.append(
            {
                'assignment': assign,
                'student_count': student_count,
                'assessment_count': assessment_count,
            }
        )

    return render(
        request,
        'staff/dashboard.html',
        {
            'staff_profile': staff_profile,
            'ci_summaries': ci_summaries,
            'sh_summaries': sh_summaries,
            'is_class_incharge': bool(ci_assignments),
            'is_subject_handler': bool(sh_assignments),
        },
    )


@staff_required
def class_incharge_dashboard_view(request):
    """Class Incharge Dashboard restricted strictly to classes assigned to the logged-in staff."""
    staff_profile = _get_staff_profile_or_redirect(request)
    if not staff_profile:
        return redirect('accounts:login')

    assignments = list(
        ClassInchargeAssignment.objects.filter(staff=staff_profile, is_active=True)
        .select_related('academic_class__department')
    )
    if not assignments:
        messages.error(request, 'Access denied: You are not assigned as a Class Incharge.')
        return redirect('staff:dashboard')

    selected_class_id = request.GET.get('class_id')
    if selected_class_id and selected_class_id.isdigit():
        selected_assignment = next(
            (a for a in assignments if a.academic_class_id == int(selected_class_id)), None
        )
        if selected_assignment is None:
            messages.error(request, 'Access denied: You are not authorized to view that class.')
            return redirect('staff:class_incharge')
    else:
        selected_assignment = assignments[0]

    academic_class = selected_assignment.academic_class
    search_q = request.GET.get('q', '').strip()
    subject_id = request.GET.get('subject_id', '').strip()
    low_only = request.GET.get('low_only') == '1'

    settings_obj = CollegeSettings.get_settings()
    table_data = get_class_attendance_table(
        academic_class=academic_class,
        subject_id=int(subject_id) if subject_id.isdigit() else None,
        search_query=search_q,
        low_only=low_only,
        settings_obj=settings_obj,
    )
    daily_summary = get_daily_class_summary(academic_class, limit=8)

    class_subjects = Subject.objects.filter(
        department=academic_class.department,
        semester=academic_class.semester,
        is_active=True,
    ).order_by('subject_code')

    # Handle CSV export directly from Class Incharge dashboard
    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        filename = f'class_attendance_{academic_class.department.department_code}_Y{academic_class.year_of_study}_{academic_class.section}.csv'
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        writer = csv.writer(response)
        writer.writerow(
            [
                'Student ID',
                'Student Name',
                'Classes Conducted',
                'Classes Attended',
                'Classes Absent',
                'Attendance Percentage',
                'Status',
            ]
        )
        for row in table_data['rows']:
            writer.writerow(
                [
                    row['student'].student_id,
                    row['student'].full_name,
                    row['conducted'],
                    row['attended'],
                    row['absent'],
                    f"{row['percentage']}%" if row['percentage'] is not None else 'N/A',
                    row['status']['label'],
                ]
            )
        return response

    return render(
        request,
        'staff/class_incharge.html',
        {
            'staff_profile': staff_profile,
            'assignments': assignments,
            'selected_assignment': selected_assignment,
            'academic_class': academic_class,
            'table_data': table_data,
            'daily_summary': daily_summary,
            'class_subjects': class_subjects,
            'search_q': search_q,
            'subject_id': subject_id,
            'low_only': low_only,
            'settings_obj': settings_obj,
        },
    )


@staff_required
def subject_handler_dashboard_view(request):
    """Subject Handler Dashboard restricted strictly to assigned subjects and student groups."""
    staff_profile = _get_staff_profile_or_redirect(request)
    if not staff_profile:
        return redirect('accounts:login')

    assignments = list(
        SubjectHandlerAssignment.objects.filter(staff=staff_profile, is_active=True)
        .select_related('subject__department', 'academic_class__department')
        .prefetch_related('subject__assessments')
        .order_by('subject__subject_code')
    )
    if not assignments:
        messages.error(request, 'Access denied: You are not assigned as a Subject Handler.')
        return redirect('staff:dashboard')

    selected_assign_id = request.GET.get('assignment_id')
    if selected_assign_id and selected_assign_id.isdigit():
        selected_assignment = next((a for a in assignments if a.id == int(selected_assign_id)), None)
        if selected_assignment is None:
            messages.error(request, 'Access denied: That subject assignment does not belong to you.')
            return redirect('staff:subject_handler')
    else:
        selected_assignment = assignments[0]

    enrolled_students = (
        StudentProfile.objects.filter(
            enrollments__subject=selected_assignment.subject,
            enrollments__academic_class=selected_assignment.academic_class,
            enrollments__enrollment_status=StudentSubjectEnrollment.Status.ACTIVE,
            user__is_active=True,
        )
        .select_related('user', 'department')
        .distinct()
        .order_by('student_id')
    )
    assessments = selected_assignment.subject.assessments.order_by('display_order', 'id')

    return render(
        request,
        'staff/subject_handler.html',
        {
            'staff_profile': staff_profile,
            'assignments': assignments,
            'selected_assignment': selected_assignment,
            'enrolled_students': enrolled_students,
            'assessments': assessments,
        },
    )
