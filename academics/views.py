import csv
import io
import json
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Count, ProtectedError, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required
from accounts.models import User
from academics.forms import (
    AcademicClassForm,
    AssessmentForm,
    ClassInchargeAssignmentForm,
    CollegeSettingsForm,
    DepartmentForm,
    StaffCreateEditForm,
    StudentCSVImportForm,
    StudentCreateEditForm,
    SubjectForm,
    SubjectHandlerAssignmentForm,
)
from academics.models import AcademicClass, AuditLog, CollegeSettings, Department, Subject, log_audit
from assessments.models import Assessment, InternalMark, MarkChangeHistory
from assessments.services import validate_subject_assessment_rules
from attendance.models import AttendanceRecord, AttendanceSession
from attendance.services import calculate_percentage, classify_attendance_status
from staff.models import ClassInchargeAssignment, StaffProfile, SubjectHandlerAssignment
from students.models import StudentProfile, StudentSubjectEnrollment


@admin_required
def admin_dashboard_view(request):
    """Comprehensive Admin Dashboard with live DB statistics and Chart.js datasets."""
    settings_obj = CollegeSettings.get_settings()

    total_students = StudentProfile.objects.filter(user__is_active=True).count()
    total_staff = StaffProfile.objects.filter(user__is_active=True).count()
    total_departments = Department.objects.count()
    total_classes = AcademicClass.objects.filter(is_active=True).count()
    total_subjects = Subject.objects.filter(is_active=True).count()
    total_sessions = AttendanceSession.objects.count()

    # Overall attendance metrics from real DB records
    att_agg = AttendanceRecord.objects.aggregate(
        total=Count('id'),
        present=Count('id', filter=Q(attendance_status=AttendanceRecord.Status.PRESENT)),
        absent=Count('id', filter=Q(attendance_status=AttendanceRecord.Status.ABSENT)),
    )
    overall_att_pct = calculate_percentage(att_agg['present'] or 0, att_agg['total'] or 0)
    overall_att_status = classify_attendance_status(overall_att_pct, settings_obj)

    # Low attendance students count
    student_att = StudentProfile.objects.filter(user__is_active=True).annotate(
        conducted=Count('attendance_records'),
        attended=Count(
            'attendance_records',
            filter=Q(attendance_records__attendance_status=AttendanceRecord.Status.PRESENT),
        ),
    )
    low_attendance_students = 0
    for st in student_att:
        pct = calculate_percentage(st.attended, st.conducted)
        if pct is not None and pct < settings_obj.minimum_attendance_percentage:
            low_attendance_students += 1

    # Internal marks summary
    total_marks = InternalMark.objects.count()
    published_marks = InternalMark.objects.filter(
        publication_status=Assessment.PublicationStatus.PUBLISHED
    ).count()
    unpublished_marks = total_marks - published_marks

    # Department breakdown for table & Chart.js
    departments = Department.objects.all().order_by('department_code')
    dept_breakdown = []
    chart_dept_labels = []
    chart_dept_students = []
    chart_dept_attendance = []

    for dept in departments:
        s_count = StudentProfile.objects.filter(department=dept, user__is_active=True).count()
        d_att = AttendanceRecord.objects.filter(student__department=dept).aggregate(
            total=Count('id'),
            present=Count('id', filter=Q(attendance_status=AttendanceRecord.Status.PRESENT)),
        )
        d_pct = calculate_percentage(d_att['present'] or 0, d_att['total'] or 0)
        d_status = classify_attendance_status(d_pct, settings_obj)
        dept_breakdown.append(
            {
                'department': dept,
                'student_count': s_count,
                'staff_count': StaffProfile.objects.filter(department=dept, user__is_active=True).count(),
                'subject_count': Subject.objects.filter(department=dept, is_active=True).count(),
                'attendance_pct': d_pct,
                'status': d_status,
            }
        )
        chart_dept_labels.append(dept.department_code)
        chart_dept_students.append(s_count)
        chart_dept_attendance.append(float(d_pct) if d_pct is not None else 0.0)

    recent_audits = AuditLog.objects.select_related('user').order_by('-timestamp')[:8]

    return render(
        request,
        'admin_dashboard/dashboard.html',
        {
            'total_students': total_students,
            'total_staff': total_staff,
            'total_departments': total_departments,
            'total_classes': total_classes,
            'total_subjects': total_subjects,
            'total_sessions': total_sessions,
            'overall_att_pct': overall_att_pct,
            'overall_att_status': overall_att_status,
            'total_att_records': att_agg['total'] or 0,
            'present_att_records': att_agg['present'] or 0,
            'absent_att_records': att_agg['absent'] or 0,
            'low_attendance_students': low_attendance_students,
            'total_marks': total_marks,
            'published_marks': published_marks,
            'unpublished_marks': unpublished_marks,
            'dept_breakdown': dept_breakdown,
            'recent_audits': recent_audits,
            'chart_data_json': json.dumps(
                {
                    'dept_labels': chart_dept_labels,
                    'dept_students': chart_dept_students,
                    'dept_attendance': chart_dept_attendance,
                    'overall_present': att_agg['present'] or 0,
                    'overall_absent': att_agg['absent'] or 0,
                    'overall_pct': float(overall_att_pct) if overall_att_pct is not None else 0.0,
                }
            ),
        },
    )


# ---------------------------------------------------------------------------
# Department Management
# ---------------------------------------------------------------------------
@admin_required
def department_list_view(request):
    departments = Department.objects.annotate(
        student_count=Count('students', distinct=True),
        staff_count=Count('staff_members', distinct=True),
        subject_count=Count('subjects', distinct=True),
    ).order_by('department_code')

    edit_id = request.GET.get('edit')
    edit_instance = get_object_or_404(Department, pk=edit_id) if edit_id else None

    if request.method == 'POST':
        target_id = request.POST.get('department_id')
        instance = get_object_or_404(Department, pk=target_id) if target_id else None
        form = DepartmentForm(request.POST, instance=instance)
        if form.is_valid():
            dept = form.save()
            action = 'UPDATE_DEPARTMENT' if instance else 'CREATE_DEPARTMENT'
            log_audit(request.user, action, 'Department', dept.pk, f'Saved department {dept}.')
            messages.success(request, f'Department "{dept}" saved successfully.')
            return redirect('academics:department_list')
    else:
        form = DepartmentForm(instance=edit_instance)

    return render(
        request,
        'admin_dashboard/departments.html',
        {'departments': departments, 'form': form, 'edit_instance': edit_instance},
    )


@admin_required
@require_POST
def department_delete_view(request, pk):
    dept = get_object_or_404(Department, pk=pk)
    try:
        label = str(dept)
        dept.delete()
        log_audit(request.user, 'DELETE_DEPARTMENT', 'Department', pk, f'Deleted department {label}.')
        messages.success(request, f'Department "{label}" deleted.')
    except ProtectedError:
        messages.error(
            request,
            f'Cannot delete "{dept}" because classes, students, staff, or subjects are linked to it.',
        )
    return redirect('academics:department_list')


# ---------------------------------------------------------------------------
# Class Management
# ---------------------------------------------------------------------------
@admin_required
def class_list_view(request):
    dept_filter = request.GET.get('department', '')
    year_filter = request.GET.get('academic_year', '')

    classes = AcademicClass.objects.select_related('department').annotate(
        student_count=Count('students', distinct=True),
    )
    if dept_filter:
        classes = classes.filter(department_id=dept_filter)
    if year_filter:
        classes = classes.filter(academic_year=year_filter)

    edit_id = request.GET.get('edit')
    edit_instance = get_object_or_404(AcademicClass, pk=edit_id) if edit_id else None

    if request.method == 'POST':
        target_id = request.POST.get('class_id')
        instance = get_object_or_404(AcademicClass, pk=target_id) if target_id else None
        form = AcademicClassForm(request.POST, instance=instance)
        if form.is_valid():
            cls = form.save()
            action = 'UPDATE_CLASS' if instance else 'CREATE_CLASS'
            log_audit(request.user, action, 'AcademicClass', cls.pk, f'Saved class {cls}.')
            messages.success(request, f'Class "{cls}" saved successfully.')
            return redirect('academics:class_list')
    else:
        initial = {} if edit_instance else {'academic_year': CollegeSettings.get_settings().academic_year}
        form = AcademicClassForm(instance=edit_instance, initial=initial)

    academic_years = (
        AcademicClass.objects.values_list('academic_year', flat=True).distinct().order_by('-academic_year')
    )
    return render(
        request,
        'admin_dashboard/classes.html',
        {
            'classes': classes,
            'form': form,
            'edit_instance': edit_instance,
            'departments': Department.objects.all(),
            'academic_years': academic_years,
            'dept_filter': dept_filter,
            'year_filter': year_filter,
        },
    )


@admin_required
@require_POST
def class_auto_enroll_subjects_view(request, pk):
    """Enroll all active students in a class into matching department + semester subjects."""
    academic_class = get_object_or_404(AcademicClass, pk=pk)
    students = StudentProfile.objects.filter(academic_class=academic_class, user__is_active=True)
    subjects = Subject.objects.filter(
        department=academic_class.department,
        semester=academic_class.semester,
        is_active=True,
    )

    created_count = 0
    for subj in subjects:
        sections = [s.strip().upper() for s in subj.applicable_sections.split(',') if s.strip()]
        if 'ALL' not in sections and academic_class.section.upper() not in sections:
            continue
        for student in students:
            _, created = StudentSubjectEnrollment.objects.get_or_create(
                student=student,
                subject=subj,
                academic_class=academic_class,
                academic_year=academic_class.academic_year,
                defaults={'enrollment_status': StudentSubjectEnrollment.Status.ACTIVE},
            )
            if created:
                created_count += 1

    log_audit(
        request.user,
        'BULK_ENROLL_CLASS',
        'AcademicClass',
        academic_class.pk,
        f'Auto-enrolled students in {academic_class} into semester subjects ({created_count} new enrollments).',
    )
    messages.success(
        request,
        f'Subject registration complete for {academic_class.label}: {created_count} new enrollments created.',
    )
    return redirect('academics:class_list')


# ---------------------------------------------------------------------------
# Student Management
# ---------------------------------------------------------------------------
@admin_required
def student_list_view(request):
    q = request.GET.get('q', '').strip()
    dept_id = request.GET.get('department', '')
    year_filter = request.GET.get('year', '')
    status_filter = request.GET.get('status', '')

    students = StudentProfile.objects.select_related('user', 'department', 'academic_class').order_by(
        'student_id'
    )
    if q:
        students = students.filter(
            Q(student_id__icontains=q)
            | Q(full_name__icontains=q)
            | Q(registered_email__icontains=q)
            | Q(user__username__icontains=q)
        )
    if dept_id:
        students = students.filter(department_id=dept_id)
    if year_filter:
        students = students.filter(year_of_study=year_filter)
    if status_filter == 'active':
        students = students.filter(user__is_active=True)
    elif status_filter == 'inactive':
        students = students.filter(user__is_active=False)

    return render(
        request,
        'admin_dashboard/students_list.html',
        {
            'students': students,
            'departments': Department.objects.all(),
            'q': q,
            'dept_id': dept_id,
            'year_filter': year_filter,
            'status_filter': status_filter,
            'csv_form': StudentCSVImportForm(),
        },
    )


@admin_required
def student_create_view(request):
    if request.method == 'POST':
        form = StudentCreateEditForm(request.POST)
        if form.is_valid():
            student = form.save()
            # Optionally enroll in selected subjects
            subject_ids = request.POST.getlist('enroll_subjects')
            if subject_ids and student.academic_class:
                for sid in subject_ids:
                    subj = Subject.objects.filter(pk=sid, is_active=True).first()
                    if subj:
                        StudentSubjectEnrollment.objects.get_or_create(
                            student=student,
                            subject=subj,
                            academic_class=student.academic_class,
                            academic_year=student.academic_year,
                            defaults={'enrollment_status': StudentSubjectEnrollment.Status.ACTIVE},
                        )
            log_audit(request.user, 'CREATE_STUDENT', 'StudentProfile', student.pk, f'Added student {student}.')
            messages.success(request, f'Student "{student}" added successfully.')
            return redirect('academics:student_list')
    else:
        form = StudentCreateEditForm()

    return render(
        request,
        'admin_dashboard/student_form.html',
        {
            'form': form,
            'mode': 'create',
            'all_subjects': Subject.objects.select_related('department').filter(is_active=True),
            'enrolled_subject_ids': [],
        },
    )


@admin_required
def student_edit_view(request, pk):
    student = get_object_or_404(StudentProfile.objects.select_related('user', 'academic_class'), pk=pk)
    current_enrollments = list(
        student.enrollments.filter(enrollment_status=StudentSubjectEnrollment.Status.ACTIVE).values_list(
            'subject_id', flat=True
        )
    )

    if request.method == 'POST':
        form = StudentCreateEditForm(request.POST, instance=student)
        if form.is_valid():
            student = form.save()
            selected_ids = {int(sid) for sid in request.POST.getlist('enroll_subjects') if sid.isdigit()}
            if student.academic_class:
                for sid in selected_ids:
                    subj = Subject.objects.filter(pk=sid, is_active=True).first()
                    if subj:
                        StudentSubjectEnrollment.objects.update_or_create(
                            student=student,
                            subject=subj,
                            academic_class=student.academic_class,
                            academic_year=student.academic_year,
                            defaults={'enrollment_status': StudentSubjectEnrollment.Status.ACTIVE},
                        )
                # Drop unchecked enrollments for current academic year
                student.enrollments.filter(
                    academic_year=student.academic_year,
                    enrollment_status=StudentSubjectEnrollment.Status.ACTIVE,
                ).exclude(subject_id__in=selected_ids).update(
                    enrollment_status=StudentSubjectEnrollment.Status.DROPPED
                )
            log_audit(request.user, 'UPDATE_STUDENT', 'StudentProfile', student.pk, f'Updated student {student}.')
            messages.success(request, f'Student "{student}" updated successfully.')
            return redirect('academics:student_list')
    else:
        form = StudentCreateEditForm(instance=student)

    return render(
        request,
        'admin_dashboard/student_form.html',
        {
            'form': form,
            'student': student,
            'mode': 'edit',
            'all_subjects': Subject.objects.select_related('department').filter(is_active=True),
            'enrolled_subject_ids': current_enrollments,
        },
    )


@admin_required
def student_detail_view(request, pk):
    from attendance.services import get_student_attendance_summary
    from assessments.services import calculate_student_subject_internal_marks

    student = get_object_or_404(
        StudentProfile.objects.select_related('user', 'department', 'academic_class'), pk=pk
    )
    att_summary = get_student_attendance_summary(student)
    enrollments = student.enrollments.select_related('subject', 'academic_class').filter(
        enrollment_status=StudentSubjectEnrollment.Status.ACTIVE
    )
    marks_breakdown = [
        calculate_student_subject_internal_marks(student, enr.subject, published_only=False)
        for enr in enrollments
    ]
    return render(
        request,
        'admin_dashboard/student_detail.html',
        {
            'student': student,
            'att_summary': att_summary,
            'marks_breakdown': marks_breakdown,
        },
    )


@admin_required
@require_POST
def student_toggle_active_view(request, pk):
    student = get_object_or_404(StudentProfile.objects.select_related('user'), pk=pk)
    student.user.is_active = not student.user.is_active
    student.user.save(update_fields=['is_active'])
    state = 'activated' if student.user.is_active else 'deactivated'
    log_audit(
        request.user,
        'TOGGLE_STUDENT_STATUS',
        'StudentProfile',
        student.pk,
        f'Student {student.student_id} account {state}.',
    )
    messages.success(request, f'Student "{student.full_name}" account {state}.')
    return redirect('academics:student_list')


@admin_required
@require_POST
def student_import_csv_view(request):
    """Bulk import students from CSV with row-by-row validation."""
    form = StudentCSVImportForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, 'Please upload a valid CSV file.')
        return redirect('academics:student_list')

    csv_file = form.cleaned_data['csv_file']
    try:
        decoded = csv_file.read().decode('utf-8-sig')
    except UnicodeDecodeError:
        messages.error(request, 'CSV file must be UTF-8 encoded.')
        return redirect('academics:student_list')

    reader = csv.DictReader(io.StringIO(decoded))
    required_cols = {
        'student_id',
        'full_name',
        'username',
        'email',
        'password',
        'department_code',
        'year_of_study',
        'section',
        'semester',
        'academic_year',
    }
    if not reader.fieldnames or not required_cols.issubset({c.strip() for c in reader.fieldnames}):
        messages.error(
            request,
            f'Missing required CSV columns. Expected: {", ".join(sorted(required_cols))}',
        )
        return redirect('academics:student_list')

    created_count = 0
    errors = []
    for idx, row in enumerate(reader, start=2):
        try:
            with transaction.atomic():
                sid = row['student_id'].strip().upper()
                username = row['username'].strip()
                email = row['email'].strip().lower()
                password = row['password'].strip()
                dept_code = row['department_code'].strip().upper()
                year_val = int(row['year_of_study'].strip())
                section = row['section'].strip().upper()
                sem_val = int(row['semester'].strip())
                acad_year = row['academic_year'].strip()

                if len(password) < 8:
                    raise ValueError('Password must be at least 8 characters.')
                dept = Department.objects.filter(department_code=dept_code).first()
                if not dept:
                    raise ValueError(f'Unknown department code "{dept_code}".')

                academic_class, _ = AcademicClass.objects.get_or_create(
                    department=dept,
                    year_of_study=year_val,
                    section=section,
                    semester=sem_val,
                    academic_year=acad_year,
                )
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    role=User.Role.STUDENT,
                )
                StudentProfile.objects.create(
                    user=user,
                    student_id=sid,
                    full_name=row['full_name'].strip(),
                    department=dept,
                    academic_class=academic_class,
                    year_of_study=year_val,
                    section=section,
                    semester=sem_val,
                    academic_year=acad_year,
                    registered_email=email,
                )
                created_count += 1
        except (ValueError, IntegrityError) as exc:
            errors.append(f'Row {idx}: {exc}')

    log_audit(
        request.user,
        'IMPORT_STUDENTS_CSV',
        'StudentProfile',
        '',
        f'Imported {created_count} students from CSV ({len(errors)} rows skipped).',
    )
    if created_count:
        messages.success(request, f'Successfully imported {created_count} student(s).')
    if errors:
        preview = '; '.join(errors[:5])
        messages.warning(request, f'{len(errors)} row(s) skipped: {preview}')
    return redirect('academics:student_list')


@admin_required
def student_export_csv_view(request):
    """Export student records to CSV."""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="students_export.csv"'
    writer = csv.writer(response)
    writer.writerow(
        [
            'Student ID',
            'Full Name',
            'Username',
            'Email',
            'Department',
            'Year',
            'Section',
            'Semester',
            'Academic Year',
            'Status',
        ]
    )
    for s in StudentProfile.objects.select_related('user', 'department').order_by('student_id'):
        writer.writerow(
            [
                s.student_id,
                s.full_name,
                s.user.username,
                s.registered_email,
                s.department.department_code,
                s.year_of_study,
                s.section,
                s.semester,
                s.academic_year,
                'Active' if s.user.is_active else 'Inactive',
            ]
        )
    return response


# ---------------------------------------------------------------------------
# Staff Management
# ---------------------------------------------------------------------------
@admin_required
def staff_list_view(request):
    q = request.GET.get('q', '').strip()
    dept_id = request.GET.get('department', '')

    staff_qs = (
        StaffProfile.objects.select_related('user', 'department')
        .prefetch_related(
            'class_incharge_assignments__academic_class__department',
            'subject_handler_assignments__subject',
            'subject_handler_assignments__academic_class',
        )
        .order_by('staff_id')
    )
    if q:
        staff_qs = staff_qs.filter(
            Q(staff_id__icontains=q)
            | Q(full_name__icontains=q)
            | Q(registered_email__icontains=q)
            | Q(designation__icontains=q)
        )
    if dept_id:
        staff_qs = staff_qs.filter(department_id=dept_id)

    return render(
        request,
        'admin_dashboard/staff_list.html',
        {
            'staff_members': staff_qs,
            'departments': Department.objects.all(),
            'q': q,
            'dept_id': dept_id,
        },
    )


@admin_required
def staff_create_view(request):
    if request.method == 'POST':
        form = StaffCreateEditForm(request.POST)
        if form.is_valid():
            staff_obj = form.save()
            log_audit(request.user, 'CREATE_STAFF', 'StaffProfile', staff_obj.pk, f'Added staff {staff_obj}.')
            messages.success(request, f'Staff member "{staff_obj}" created successfully.')
            return redirect('academics:staff_list')
    else:
        form = StaffCreateEditForm()
    return render(request, 'admin_dashboard/staff_form.html', {'form': form, 'mode': 'create'})


@admin_required
def staff_edit_view(request, pk):
    staff_obj = get_object_or_404(StaffProfile.objects.select_related('user'), pk=pk)
    if request.method == 'POST':
        form = StaffCreateEditForm(request.POST, instance=staff_obj)
        if form.is_valid():
            staff_obj = form.save()
            log_audit(request.user, 'UPDATE_STAFF', 'StaffProfile', staff_obj.pk, f'Updated staff {staff_obj}.')
            messages.success(request, f'Staff member "{staff_obj}" updated.')
            return redirect('academics:staff_list')
    else:
        form = StaffCreateEditForm(instance=staff_obj)
    return render(
        request, 'admin_dashboard/staff_form.html', {'form': form, 'staff_obj': staff_obj, 'mode': 'edit'}
    )


@admin_required
@require_POST
def staff_toggle_active_view(request, pk):
    staff_obj = get_object_or_404(StaffProfile.objects.select_related('user'), pk=pk)
    staff_obj.user.is_active = not staff_obj.user.is_active
    staff_obj.user.save(update_fields=['is_active'])
    state = 'activated' if staff_obj.user.is_active else 'deactivated'
    log_audit(
        request.user,
        'TOGGLE_STAFF_STATUS',
        'StaffProfile',
        staff_obj.pk,
        f'Staff {staff_obj.staff_id} account {state}.',
    )
    messages.success(request, f'Staff "{staff_obj.full_name}" account {state}.')
    return redirect('academics:staff_list')


# ---------------------------------------------------------------------------
# Subject & Assessment Configuration Management
# ---------------------------------------------------------------------------
@admin_required
def subject_list_view(request):
    dept_id = request.GET.get('department', '')
    sem_filter = request.GET.get('semester', '')

    subjects = Subject.objects.select_related('department').prefetch_related('assessments').order_by(
        'department__department_code', 'semester', 'subject_code'
    )
    if dept_id:
        subjects = subjects.filter(department_id=dept_id)
    if sem_filter:
        subjects = subjects.filter(semester=sem_filter)

    subject_rows = []
    for subj in subjects:
        validation = validate_subject_assessment_rules(subj)
        subject_rows.append({'subject': subj, 'validation': validation})

    return render(
        request,
        'admin_dashboard/subjects_list.html',
        {
            'subject_rows': subject_rows,
            'departments': Department.objects.all(),
            'dept_id': dept_id,
            'sem_filter': sem_filter,
        },
    )


@admin_required
def subject_create_view(request):
    if request.method == 'POST':
        form = SubjectForm(request.POST)
        if form.is_valid():
            subj = form.save()
            log_audit(request.user, 'CREATE_SUBJECT', 'Subject', subj.pk, f'Created subject {subj}.')
            messages.success(
                request,
                f'Subject "{subj}" created. Now configure its assessments and weightage below.',
            )
            return redirect('academics:subject_assessments', pk=subj.pk)
    else:
        settings_obj = CollegeSettings.get_settings()
        form = SubjectForm(
            initial={
                'maximum_internal_marks': settings_obj.default_final_internal_maximum,
                'rounding_rule': settings_obj.default_rounding_rule,
            }
        )
    return render(request, 'admin_dashboard/subject_form.html', {'form': form, 'mode': 'create'})


@admin_required
def subject_edit_view(request, pk):
    subj = get_object_or_404(Subject, pk=pk)
    if request.method == 'POST':
        form = SubjectForm(request.POST, instance=subj)
        if form.is_valid():
            subj = form.save()
            log_audit(request.user, 'UPDATE_SUBJECT', 'Subject', subj.pk, f'Updated subject {subj}.')
            messages.success(request, f'Subject "{subj}" updated.')
            return redirect('academics:subject_list')
    else:
        form = SubjectForm(instance=subj)
    return render(
        request, 'admin_dashboard/subject_form.html', {'form': form, 'subject': subj, 'mode': 'edit'}
    )


@admin_required
def subject_assessments_view(request, pk):
    """Configure subject assessments, max marks, weightage, and validate mathematical rules."""
    subject = get_object_or_404(Subject.objects.select_related('department'), pk=pk)
    edit_id = request.GET.get('edit')
    edit_assessment = get_object_or_404(Assessment, pk=edit_id, subject=subject) if edit_id else None

    if request.method == 'POST':
        target_id = request.POST.get('assessment_id')
        instance = get_object_or_404(Assessment, pk=target_id, subject=subject) if target_id else None
        form = AssessmentForm(request.POST, instance=instance)
        form.instance.subject = subject
        if not instance:
            form.instance.created_by = request.user
        if form.is_valid():
            assessment = form.save()
            action = 'UPDATE_ASSESSMENT' if instance else 'CREATE_ASSESSMENT'
            log_audit(
                request.user,
                action,
                'Assessment',
                assessment.pk,
                f'Saved assessment "{assessment.assessment_name}" for {subject.subject_code}.',
            )
            messages.success(request, f'Assessment "{assessment.assessment_name}" saved.')
            return redirect('academics:subject_assessments', pk=subject.pk)
    else:
        next_order = subject.assessments.count() + 1
        form = AssessmentForm(
            instance=edit_assessment,
            initial={'display_order': next_order} if not edit_assessment else None,
        )

    assessments = subject.assessments.order_by('display_order', 'id')
    validation = validate_subject_assessment_rules(subject)

    return render(
        request,
        'admin_dashboard/subject_assessments.html',
        {
            'subject': subject,
            'assessments': assessments,
            'form': form,
            'edit_assessment': edit_assessment,
            'validation': validation,
        },
    )


@admin_required
@require_POST
def assessment_delete_view(request, pk):
    assessment = get_object_or_404(Assessment.objects.select_related('subject'), pk=pk)
    subject_id = assessment.subject_id
    try:
        name = assessment.assessment_name
        assessment.delete()
        log_audit(
            request.user,
            'DELETE_ASSESSMENT',
            'Assessment',
            pk,
            f'Deleted assessment "{name}" from {assessment.subject.subject_code}.',
        )
        messages.success(request, f'Assessment "{name}" removed.')
    except ProtectedError:
        messages.error(
            request,
            f'Cannot delete "{assessment.assessment_name}" because student marks already exist for it.',
        )
    return redirect('academics:subject_assessments', pk=subject_id)


# ---------------------------------------------------------------------------
# Assign Class Incharge & Assign Subject Handler
# ---------------------------------------------------------------------------
@admin_required
def assign_class_incharge_view(request):
    """Dedicated 'Assign Class Incharge' page with conflict prevention and CRUD."""
    edit_id = request.GET.get('edit')
    edit_instance = get_object_or_404(ClassInchargeAssignment, pk=edit_id) if edit_id else None

    if request.method == 'POST':
        target_id = request.POST.get('assignment_id')
        instance = get_object_or_404(ClassInchargeAssignment, pk=target_id) if target_id else None
        form = ClassInchargeAssignmentForm(request.POST, instance=instance)
        if form.is_valid():
            assignment = form.save(commit=False)
            assignment.assigned_by = request.user
            assignment.save()
            action = 'UPDATE_CLASS_INCHARGE' if instance else 'ASSIGN_CLASS_INCHARGE'
            log_audit(
                request.user,
                action,
                'ClassInchargeAssignment',
                assignment.pk,
                f'Assigned {assignment.staff.full_name} as Class Incharge for {assignment.academic_class}.',
            )
            messages.success(request, f'Class Incharge assignment saved for {assignment.academic_class.label}.')
            return redirect('academics:assign_class_incharge')
    else:
        form = ClassInchargeAssignmentForm(instance=edit_instance)

    assignments = ClassInchargeAssignment.objects.select_related(
        'staff__department',
        'academic_class__department',
        'assigned_by',
    ).order_by('-is_active', '-assigned_at')

    return render(
        request,
        'admin_dashboard/assign_class_incharge.html',
        {
            'form': form,
            'assignments': assignments,
            'edit_instance': edit_instance,
        },
    )


@admin_required
@require_POST
def remove_class_incharge_view(request, pk):
    assignment = get_object_or_404(ClassInchargeAssignment, pk=pk)
    desc = str(assignment)
    assignment.delete()
    log_audit(
        request.user,
        'REMOVE_CLASS_INCHARGE',
        'ClassInchargeAssignment',
        pk,
        f'Removed Class Incharge assignment: {desc}.',
    )
    messages.success(request, f'Removed assignment: {desc}.')
    return redirect('academics:assign_class_incharge')


@admin_required
def assign_subject_handler_view(request):
    """Dedicated 'Assign Subject Handler' page."""
    edit_id = request.GET.get('edit')
    edit_instance = get_object_or_404(SubjectHandlerAssignment, pk=edit_id) if edit_id else None

    if request.method == 'POST':
        target_id = request.POST.get('assignment_id')
        instance = get_object_or_404(SubjectHandlerAssignment, pk=target_id) if target_id else None
        form = SubjectHandlerAssignmentForm(request.POST, instance=instance)
        if form.is_valid():
            assignment = form.save(commit=False)
            assignment.assigned_by = request.user
            assignment.save()
            action = 'UPDATE_SUBJECT_HANDLER' if instance else 'ASSIGN_SUBJECT_HANDLER'
            log_audit(
                request.user,
                action,
                'SubjectHandlerAssignment',
                assignment.pk,
                f'Assigned {assignment.staff.full_name} to handle {assignment.subject.subject_code} '
                f'for {assignment.academic_class.label}.',
            )
            messages.success(request, 'Subject Handler assignment saved successfully.')
            return redirect('academics:assign_subject_handler')
    else:
        form = SubjectHandlerAssignmentForm(instance=edit_instance)

    assignments = SubjectHandlerAssignment.objects.select_related(
        'staff__department',
        'subject__department',
        'academic_class__department',
        'assigned_by',
    ).order_by('-is_active', '-assigned_at')

    return render(
        request,
        'admin_dashboard/assign_subject_handler.html',
        {
            'form': form,
            'assignments': assignments,
            'edit_instance': edit_instance,
        },
    )


@admin_required
@require_POST
def remove_subject_handler_view(request, pk):
    assignment = get_object_or_404(SubjectHandlerAssignment, pk=pk)
    desc = str(assignment)
    assignment.delete()
    log_audit(
        request.user,
        'REMOVE_SUBJECT_HANDLER',
        'SubjectHandlerAssignment',
        pk,
        f'Removed Subject Handler assignment: {desc}.',
    )
    messages.success(request, f'Removed subject handler assignment: {desc}.')
    return redirect('academics:assign_subject_handler')


# ---------------------------------------------------------------------------
# Centralized Records ("All Records"), Attendance Records, Marks Records, Audit Logs
# ---------------------------------------------------------------------------
@admin_required
def all_records_view(request):
    """
    Centralized 'All Records' page allowing admins to inspect attendance,
    internal marks, students, assignments, and staff activity with rich filters.
    """
    tab = request.GET.get('tab', 'attendance')
    dept_id = request.GET.get('department', '')
    class_id = request.GET.get('academic_class', '')
    subject_id = request.GET.get('subject', '')
    staff_id = request.GET.get('staff', '')
    student_q = request.GET.get('student', '').strip()
    academic_year = request.GET.get('academic_year', '')
    pub_status = request.GET.get('pub_status', '')

    context = {
        'tab': tab,
        'departments': Department.objects.all(),
        'classes': AcademicClass.objects.select_related('department').all(),
        'subjects': Subject.objects.select_related('department').all(),
        'staff_list': StaffProfile.objects.select_related('user').all(),
        'academic_years': AcademicClass.objects.values_list('academic_year', flat=True).distinct(),
        'filters': {
            'department': dept_id,
            'academic_class': class_id,
            'subject': subject_id,
            'staff': staff_id,
            'student': student_q,
            'academic_year': academic_year,
            'pub_status': pub_status,
        },
    }

    if tab == 'attendance':
        qs = AttendanceRecord.objects.select_related(
            'attendance_session__subject',
            'attendance_session__academic_class__department',
            'student__department',
            'marked_by',
        ).order_by('-attendance_session__session_date', '-updated_at')
        if dept_id:
            qs = qs.filter(student__department_id=dept_id)
        if class_id:
            qs = qs.filter(attendance_session__academic_class_id=class_id)
        if subject_id:
            qs = qs.filter(attendance_session__subject_id=subject_id)
        if staff_id:
            staff_profile = StaffProfile.objects.filter(pk=staff_id).first()
            if staff_profile:
                qs = qs.filter(marked_by=staff_profile.user)
        if student_q:
            qs = qs.filter(Q(student__student_id__icontains=student_q) | Q(student__full_name__icontains=student_q))
        if academic_year:
            qs = qs.filter(attendance_session__academic_class__academic_year=academic_year)
        context['records'] = qs[:200]

    elif tab == 'marks':
        qs = InternalMark.objects.select_related(
            'student__department',
            'student__academic_class',
            'subject',
            'assessment',
            'entered_by',
        ).order_by('-updated_at')
        if dept_id:
            qs = qs.filter(student__department_id=dept_id)
        if class_id:
            qs = qs.filter(student__academic_class_id=class_id)
        if subject_id:
            qs = qs.filter(subject_id=subject_id)
        if staff_id:
            staff_profile = StaffProfile.objects.filter(pk=staff_id).first()
            if staff_profile:
                qs = qs.filter(entered_by=staff_profile.user)
        if student_q:
            qs = qs.filter(Q(student__student_id__icontains=student_q) | Q(student__full_name__icontains=student_q))
        if academic_year:
            qs = qs.filter(student__academic_year=academic_year)
        if pub_status:
            qs = qs.filter(publication_status=pub_status)
        context['records'] = qs[:200]

    elif tab == 'assignments':
        ci_qs = ClassInchargeAssignment.objects.select_related(
            'staff', 'academic_class__department', 'assigned_by'
        )
        sh_qs = SubjectHandlerAssignment.objects.select_related(
            'staff', 'subject', 'academic_class__department', 'assigned_by'
        )
        if dept_id:
            ci_qs = ci_qs.filter(academic_class__department_id=dept_id)
            sh_qs = sh_qs.filter(academic_class__department_id=dept_id)
        if class_id:
            ci_qs = ci_qs.filter(academic_class_id=class_id)
            sh_qs = sh_qs.filter(academic_class_id=class_id)
        if staff_id:
            ci_qs = ci_qs.filter(staff_id=staff_id)
            sh_qs = sh_qs.filter(staff_id=staff_id)
        if academic_year:
            ci_qs = ci_qs.filter(academic_year=academic_year)
            sh_qs = sh_qs.filter(academic_year=academic_year)
        context['class_incharge_records'] = ci_qs[:100]
        context['subject_handler_records'] = sh_qs[:100]

    elif tab == 'students':
        qs = StudentProfile.objects.select_related('user', 'department', 'academic_class')
        if dept_id:
            qs = qs.filter(department_id=dept_id)
        if class_id:
            qs = qs.filter(academic_class_id=class_id)
        if student_q:
            qs = qs.filter(Q(student_id__icontains=student_q) | Q(full_name__icontains=student_q))
        if academic_year:
            qs = qs.filter(academic_year=academic_year)
        context['records'] = qs[:200]

    else:  # staff_activity
        qs = AuditLog.objects.select_related('user').order_by('-timestamp')
        if staff_id:
            staff_profile = StaffProfile.objects.filter(pk=staff_id).first()
            if staff_profile:
                qs = qs.filter(user=staff_profile.user)
        context['records'] = qs[:200]

    return render(request, 'admin_dashboard/all_records.html', context)


@admin_required
def audit_logs_view(request):
    action_filter = request.GET.get('action', '')
    model_filter = request.GET.get('model', '')
    logs = AuditLog.objects.select_related('user').order_by('-timestamp')
    if action_filter:
        logs = logs.filter(action=action_filter)
    if model_filter:
        logs = logs.filter(affected_model=model_filter)

    mark_history = MarkChangeHistory.objects.select_related(
        'internal_mark__student',
        'internal_mark__assessment',
        'internal_mark__subject',
        'changed_by',
    ).order_by('-changed_at')[:100]

    return render(
        request,
        'admin_dashboard/audit_logs.html',
        {
            'logs': logs[:200],
            'mark_history': mark_history,
            'actions': AuditLog.objects.values_list('action', flat=True).distinct().order_by('action'),
            'models': AuditLog.objects.values_list('affected_model', flat=True).distinct().order_by('affected_model'),
            'action_filter': action_filter,
            'model_filter': model_filter,
        },
    )


@admin_required
def college_settings_view(request):
    settings_obj = CollegeSettings.get_settings()
    if request.method == 'POST':
        form = CollegeSettingsForm(request.POST, instance=settings_obj)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.updated_by = request.user
            obj.save()
            log_audit(
                request.user,
                'UPDATE_SETTINGS',
                'CollegeSettings',
                obj.pk,
                f'Updated college settings (Min attendance: {obj.minimum_attendance_percentage}%, '
                f'Warning: {obj.warning_attendance_percentage}%, Academic Year: {obj.academic_year}).',
            )
            messages.success(request, 'College settings saved and applied across all dashboards.')
            return redirect('academics:settings')
    else:
        form = CollegeSettingsForm(instance=settings_obj)

    return render(
        request,
        'admin_dashboard/settings.html',
        {'form': form, 'settings_obj': settings_obj},
    )
