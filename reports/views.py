import csv
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import redirect, render

from accounts.decorators import admin_required, staff_required
from academics.models import AcademicClass, CollegeSettings, Department, Subject
from assessments.services import calculate_student_subject_internal_marks
from attendance.models import AttendanceRecord
from attendance.services import (
    calculate_percentage,
    classify_attendance_status,
    get_class_attendance_table,
)
from staff.models import ClassInchargeAssignment, SubjectHandlerAssignment
from students.models import StudentProfile, StudentSubjectEnrollment


def _csv_response(filename, headers, rows):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return response


@admin_required
def admin_reports_view(request):
    """
    Comprehensive Admin Reports hub supporting:
      - class_attendance
      - student_attendance
      - subject_attendance
      - internal_marks
      - department_summary
      - low_attendance
    All reports display live DB data on screen and support one-click CSV export.
    """
    report_type = request.GET.get('type', 'department_summary')
    dept_id = request.GET.get('department', '')
    class_id = request.GET.get('academic_class', '')
    subject_id = request.GET.get('subject', '')
    export_csv = request.GET.get('export') == 'csv'

    settings_obj = CollegeSettings.get_settings()
    headers = []
    rows = []
    report_title = ''

    if report_type == 'department_summary':
        report_title = 'Department-wise Attendance & Academic Summary'
        headers = [
            'Department Code',
            'Department Name',
            'Active Students',
            'Active Staff',
            'Active Subjects',
            'Total Records',
            'Present',
            'Attendance %',
            'Status',
        ]
        depts = Department.objects.all().order_by('department_code')
        if dept_id:
            depts = depts.filter(pk=dept_id)
        for dept in depts:
            agg = AttendanceRecord.objects.filter(student__department=dept).aggregate(
                total=Count('id'),
                present=Count('id', filter=Q(attendance_status=AttendanceRecord.Status.PRESENT)),
            )
            pct = calculate_percentage(agg['present'] or 0, agg['total'] or 0)
            st = classify_attendance_status(pct, settings_obj)
            rows.append(
                [
                    dept.department_code,
                    dept.department_name,
                    StudentProfile.objects.filter(department=dept, user__is_active=True).count(),
                    dept.staff_members.filter(user__is_active=True).count(),
                    dept.subjects.filter(is_active=True).count(),
                    agg['total'] or 0,
                    agg['present'] or 0,
                    f'{pct}%' if pct is not None else 'No Classes',
                    st['label'],
                ]
            )

    elif report_type == 'class_attendance':
        report_title = 'Class Attendance Report'
        headers = [
            'Class',
            'Academic Year',
            'Total Students',
            'Conducted Records',
            'Attended Records',
            'Class Attendance %',
            'Status',
        ]
        classes = AcademicClass.objects.select_related('department').filter(is_active=True)
        if dept_id:
            classes = classes.filter(department_id=dept_id)
        if class_id:
            classes = classes.filter(pk=class_id)
        for cls in classes:
            agg = AttendanceRecord.objects.filter(attendance_session__academic_class=cls).aggregate(
                total=Count('id'),
                present=Count('id', filter=Q(attendance_status=AttendanceRecord.Status.PRESENT)),
            )
            pct = calculate_percentage(agg['present'] or 0, agg['total'] or 0)
            st = classify_attendance_status(pct, settings_obj)
            rows.append(
                [
                    cls.label,
                    cls.academic_year,
                    cls.students.filter(user__is_active=True).count(),
                    agg['total'] or 0,
                    agg['present'] or 0,
                    f'{pct}%' if pct is not None else 'No Classes',
                    st['label'],
                ]
            )

    elif report_type in ('student_attendance', 'low_attendance'):
        is_low_report = report_type == 'low_attendance'
        report_title = (
            f'Low-Attendance Students Report (Below {settings_obj.minimum_attendance_percentage}%)'
            if is_low_report
            else 'Student-wise Attendance Report'
        )
        headers = [
            'Student ID',
            'Student Name',
            'Department',
            'Class',
            'Classes Conducted',
            'Classes Attended',
            'Classes Absent',
            'Attendance %',
            'Status',
        ]
        qs = StudentProfile.objects.select_related('department', 'academic_class').filter(
            user__is_active=True
        )
        if dept_id:
            qs = qs.filter(department_id=dept_id)
        if class_id:
            qs = qs.filter(academic_class_id=class_id)
        qs = qs.annotate(
            conducted=Count('attendance_records'),
            attended=Count(
                'attendance_records',
                filter=Q(attendance_records__attendance_status=AttendanceRecord.Status.PRESENT),
            ),
            absent=Count(
                'attendance_records',
                filter=Q(attendance_records__attendance_status=AttendanceRecord.Status.ABSENT),
            ),
        ).order_by('student_id')

        for s in qs:
            pct = calculate_percentage(s.attended, s.conducted)
            st = classify_attendance_status(pct, settings_obj)
            if is_low_report and not st['is_low']:
                continue
            rows.append(
                [
                    s.student_id,
                    s.full_name,
                    s.department.department_code,
                    s.academic_class.label if s.academic_class else f'Y{s.year_of_study} {s.section}',
                    s.conducted,
                    s.attended,
                    s.absent,
                    f'{pct}%' if pct is not None else 'No Classes',
                    st['label'],
                ]
            )

    elif report_type == 'subject_attendance':
        report_title = 'Subject-wise Attendance Report'
        headers = [
            'Subject Code',
            'Subject Name',
            'Department',
            'Semester',
            'Sessions Conducted',
            'Total Records',
            'Present',
            'Attendance %',
            'Status',
        ]
        subjects = Subject.objects.select_related('department').filter(is_active=True)
        if dept_id:
            subjects = subjects.filter(department_id=dept_id)
        if subject_id:
            subjects = subjects.filter(pk=subject_id)
        for subj in subjects:
            sessions_cnt = subj.attendance_sessions.count()
            agg = AttendanceRecord.objects.filter(attendance_session__subject=subj).aggregate(
                total=Count('id'),
                present=Count('id', filter=Q(attendance_status=AttendanceRecord.Status.PRESENT)),
            )
            pct = calculate_percentage(agg['present'] or 0, agg['total'] or 0)
            st = classify_attendance_status(pct, settings_obj)
            rows.append(
                [
                    subj.subject_code,
                    subj.subject_name,
                    subj.department.department_code,
                    f'Sem {subj.semester}',
                    sessions_cnt,
                    agg['total'] or 0,
                    agg['present'] or 0,
                    f'{pct}%' if pct is not None else 'No Classes',
                    st['label'],
                ]
            )

    elif report_type == 'internal_marks':
        report_title = 'Internal Marks Report'
        headers = [
            'Student ID',
            'Student Name',
            'Class',
            'Subject Code',
            'Subject Name',
            'Calculated Internal Marks',
            'Max Internal Marks',
            'Percentage',
            'Status',
        ]
        enrollments = StudentSubjectEnrollment.objects.select_related(
            'student__department', 'academic_class__department', 'subject'
        ).filter(enrollment_status=StudentSubjectEnrollment.Status.ACTIVE)
        if dept_id:
            enrollments = enrollments.filter(student__department_id=dept_id)
        if class_id:
            enrollments = enrollments.filter(academic_class_id=class_id)
        if subject_id:
            enrollments = enrollments.filter(subject_id=subject_id)

        for enr in enrollments.order_by('student__student_id', 'subject__subject_code')[:500]:
            calc = calculate_student_subject_internal_marks(enr.student, enr.subject, published_only=False)
            rows.append(
                [
                    enr.student.student_id,
                    enr.student.full_name,
                    enr.academic_class.label,
                    enr.subject.subject_code,
                    enr.subject.subject_name,
                    str(calc['final_marks']) if calc['final_marks'] is not None else 'Pending',
                    str(calc['maximum_internal_marks']),
                    f"{calc['final_percentage']}%" if calc['final_percentage'] is not None else '-',
                    calc['status_label'],
                ]
            )

    if export_csv:
        return _csv_response(f'{report_type}_report.csv', headers, rows)

    return render(
        request,
        'reports/admin_reports.html',
        {
            'report_type': report_type,
            'report_title': report_title,
            'headers': headers,
            'rows': rows,
            'departments': Department.objects.all(),
            'classes': AcademicClass.objects.select_related('department').filter(is_active=True),
            'subjects': Subject.objects.select_related('department').filter(is_active=True),
            'dept_id': dept_id,
            'class_id': class_id,
            'subject_id': subject_id,
            'settings_obj': settings_obj,
        },
    )


@staff_required
def staff_reports_view(request):
    """Staff Student Reports scoped strictly to classes and subjects assigned to this staff member."""
    if not hasattr(request.user, 'staff_profile'):
        return redirect('accounts:login')
    staff_profile = request.user.staff_profile

    ci_assignments = list(
        ClassInchargeAssignment.objects.filter(staff=staff_profile, is_active=True)
        .select_related('academic_class__department')
    )
    sh_assignments = list(
        SubjectHandlerAssignment.objects.filter(staff=staff_profile, is_active=True)
        .select_related('subject__department', 'academic_class__department')
    )

    report_type = request.GET.get('type', 'low_attendance' if ci_assignments else 'subject_marks')
    export_csv = request.GET.get('export') == 'csv'
    settings_obj = CollegeSettings.get_settings()

    headers = []
    rows = []
    report_title = ''

    if report_type in ('class_attendance', 'low_attendance'):
        is_low = report_type == 'low_attendance'
        report_title = (
            f'Low Attendance Students in Assigned Classes (Below {settings_obj.minimum_attendance_percentage}%)'
            if is_low
            else 'Assigned Classes Attendance Report'
        )
        headers = [
            'Class',
            'Student ID',
            'Student Name',
            'Classes Conducted',
            'Classes Attended',
            'Attendance %',
            'Status',
        ]
        for ci in ci_assignments:
            data = get_class_attendance_table(
                ci.academic_class, low_only=is_low, settings_obj=settings_obj
            )
            for r in data['rows']:
                rows.append(
                    [
                        ci.academic_class.label,
                        r['student'].student_id,
                        r['student'].full_name,
                        r['conducted'],
                        r['attended'],
                        f"{r['percentage']}%" if r['percentage'] is not None else 'No Classes',
                        r['status']['label'],
                    ]
                )

    elif report_type == 'subject_marks':
        report_title = 'Assigned Subjects Internal Marks Summary'
        headers = [
            'Subject',
            'Class',
            'Student ID',
            'Student Name',
            'Calculated Internal Marks',
            'Max Marks',
            'Status',
        ]
        for sh in sh_assignments:
            students = StudentProfile.objects.filter(
                enrollments__subject=sh.subject,
                enrollments__academic_class=sh.academic_class,
                enrollments__enrollment_status=StudentSubjectEnrollment.Status.ACTIVE,
                user__is_active=True,
            ).distinct().order_by('student_id')
            for student in students:
                calc = calculate_student_subject_internal_marks(student, sh.subject, published_only=False)
                rows.append(
                    [
                        f'{sh.subject.subject_code} - {sh.subject.subject_name}',
                        sh.academic_class.label,
                        student.student_id,
                        student.full_name,
                        str(calc['final_marks']) if calc['final_marks'] is not None else 'Pending',
                        str(calc['maximum_internal_marks']),
                        calc['status_label'],
                    ]
                )

    if export_csv:
        return _csv_response(f'staff_{report_type}.csv', headers, rows)

    return render(
        request,
        'reports/staff_reports.html',
        {
            'report_type': report_type,
            'report_title': report_title,
            'headers': headers,
            'rows': rows,
            'has_ci': bool(ci_assignments),
            'has_sh': bool(sh_assignments),
            'settings_obj': settings_obj,
        },
    )
