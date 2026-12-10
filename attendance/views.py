from datetime import date
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import role_required
from academics.models import AcademicClass, Subject, log_audit
from attendance.models import AttendanceRecord, AttendanceSession
from attendance.services import calculate_percentage
from staff.models import ClassInchargeAssignment, SubjectHandlerAssignment
from students.models import StudentProfile, StudentSubjectEnrollment


def get_authorized_attendance_options(user):
    """
    Return the list of (academic_class, subject) tuples a user is authorized to mark.
    - Admin: all active classes x matching semester subjects.
    - Staff: all subjects for classes where they are Class Incharge + exact (class, subject)
      pairs where they are Subject Handler.
    """
    if user.is_admin_role:
        pairs = []
        for cls in AcademicClass.objects.select_related('department').filter(is_active=True):
            for subj in Subject.objects.filter(
                department=cls.department, semester=cls.semester, is_active=True
            ):
                pairs.append((cls, subj))
        return pairs

    if not user.is_staff_role or not hasattr(user, 'staff_profile'):
        return []

    staff_profile = user.staff_profile
    seen = set()
    pairs = []

    # 1. Class Incharge: all subjects belonging to assigned classes
    for ci in ClassInchargeAssignment.objects.filter(
        staff=staff_profile, is_active=True
    ).select_related('academic_class__department'):
        cls = ci.academic_class
        subjects = Subject.objects.filter(
            Q(department=cls.department, semester=cls.semester, is_active=True)
            | Q(student_enrollments__academic_class=cls, student_enrollments__enrollment_status='ACTIVE')
        ).distinct()
        for subj in subjects:
            key = (cls.id, subj.id)
            if key not in seen:
                seen.add(key)
                pairs.append((cls, subj))

    # 2. Subject Handler: assigned (class, subject) pairs
    for sh in SubjectHandlerAssignment.objects.filter(
        staff=staff_profile, is_active=True
    ).select_related('academic_class__department', 'subject__department'):
        key = (sh.academic_class_id, sh.subject_id)
        if key not in seen:
            seen.add(key)
            pairs.append((sh.academic_class, sh.subject))

    pairs.sort(key=lambda p: (p[0].label, p[1].subject_code))
    return pairs


def is_authorized_for_attendance(user, academic_class_id, subject_id):
    if user.is_admin_role:
        return True
    if not user.is_staff_role or not hasattr(user, 'staff_profile'):
        return False
    staff_profile = user.staff_profile
    if ClassInchargeAssignment.objects.filter(
        staff=staff_profile, academic_class_id=academic_class_id, is_active=True
    ).exists():
        return True
    if SubjectHandlerAssignment.objects.filter(
        staff=staff_profile,
        academic_class_id=academic_class_id,
        subject_id=subject_id,
        is_active=True,
    ).exists():
        return True
    return False


@role_required('STAFF', 'ADMIN')
def attendance_manage_view(request):
    """
    Record new attendance sessions (with Present/Absent toggle controls)
    and browse/filter previous attendance sessions for authorized classes/subjects.
    """
    pairs = get_authorized_attendance_options(request.user)
    if not pairs and not request.user.is_admin_role:
        messages.warning(
            request,
            'You have no active Class Incharge or Subject Handler assignments for attendance.',
        )
        return redirect('staff:dashboard')

    pair_choices = [
        {
            'key': f'{cls.id}:{subj.id}',
            'academic_class': cls,
            'subject': subj,
            'label': f'{cls.label} — {subj.subject_code} ({subj.subject_name})',
        }
        for cls, subj in pairs
    ]

    selected_key = request.POST.get('pair_key') or request.GET.get('pair_key')
    if not selected_key and pair_choices:
        # Support direct class_id & subject_id query params
        cid = request.GET.get('class_id')
        sid = request.GET.get('subject_id')
        if cid and sid and f'{cid}:{sid}' in {p['key'] for p in pair_choices}:
            selected_key = f'{cid}:{sid}'
        else:
            selected_key = pair_choices[0]['key']

    selected_class = None
    selected_subject = None
    if selected_key and ':' in selected_key:
        cid_str, sid_str = selected_key.split(':', 1)
        if cid_str.isdigit() and sid_str.isdigit():
            cid, sid = int(cid_str), int(sid_str)
            if not is_authorized_for_attendance(request.user, cid, sid):
                raise PermissionDenied('You are not authorized to manage attendance for this class/subject.')
            selected_class = get_object_or_404(AcademicClass, pk=cid)
            selected_subject = get_object_or_404(Subject, pk=sid)

    session_date_str = request.POST.get('session_date') or request.GET.get('session_date') or date.today().isoformat()
    session_number_str = request.POST.get('session_number') or request.GET.get('session_number') or '1'
    topic_str = (request.POST.get('topic') or '').strip()

    # Students enrolled in this subject & class (fallback to all active students in class if not individually enrolled)
    students = []
    if selected_class and selected_subject:
        enrolled_qs = (
            StudentProfile.objects.filter(
                enrollments__subject=selected_subject,
                enrollments__academic_class=selected_class,
                enrollments__enrollment_status=StudentSubjectEnrollment.Status.ACTIVE,
                user__is_active=True,
            )
            .select_related('user')
            .distinct()
            .order_by('student_id')
        )
        if enrolled_qs.exists():
            students = list(enrolled_qs)
        else:
            students = list(
                StudentProfile.objects.filter(
                    academic_class=selected_class, user__is_active=True
                ).order_by('student_id')
            )

    if request.method == 'POST' and selected_class and selected_subject:
        try:
            parsed_date = date.fromisoformat(session_date_str)
            session_num = int(session_number_str)
            if session_num < 1:
                raise ValueError('Session number must be 1 or greater.')
        except ValueError as exc:
            messages.error(request, f'Invalid date or session number: {exc}')
            return redirect(request.path + f'?pair_key={selected_key}')

        if not students:
            messages.error(request, 'No active students found for this class and subject.')
            return redirect(request.path + f'?pair_key={selected_key}')

        # Check for duplicate session before creating
        existing_session = AttendanceSession.objects.filter(
            subject=selected_subject,
            academic_class=selected_class,
            session_date=parsed_date,
            session_number=session_num,
        ).first()
        if existing_session:
            messages.warning(
                request,
                f'Attendance for {selected_subject.subject_code} on {parsed_date} (Session {session_num}) '
                f'already exists. Redirected to edit that session instead of creating a duplicate.',
            )
            return redirect('attendance:edit_session', pk=existing_session.pk)

        try:
            with transaction.atomic():
                session = AttendanceSession.objects.create(
                    subject=selected_subject,
                    academic_class=selected_class,
                    session_date=parsed_date,
                    session_number=session_num,
                    topic=topic_str,
                    created_by=request.user,
                )
                present_count = 0
                for student in students:
                    raw_status = request.POST.get(f'status_{student.id}', AttendanceRecord.Status.ABSENT)
                    status_val = (
                        AttendanceRecord.Status.PRESENT
                        if raw_status == AttendanceRecord.Status.PRESENT
                        else AttendanceRecord.Status.ABSENT
                    )
                    if status_val == AttendanceRecord.Status.PRESENT:
                        present_count += 1
                    AttendanceRecord.objects.create(
                        attendance_session=session,
                        student=student,
                        attendance_status=status_val,
                        remarks=(request.POST.get(f'remarks_{student.id}') or '').strip(),
                        marked_by=request.user,
                    )

                log_audit(
                    request.user,
                    'RECORD_ATTENDANCE',
                    'AttendanceSession',
                    session.pk,
                    f'Recorded attendance for {selected_subject.subject_code} ({selected_class.label}) '
                    f'on {parsed_date} Session {session_num}: {present_count}/{len(students)} present.',
                )
            messages.success(
                request,
                f'Attendance saved for {selected_subject.subject_code} on {parsed_date} '
                f'({present_count}/{len(students)} present).',
            )
            return redirect(request.path + f'?pair_key={selected_key}')
        except IntegrityError:
            messages.error(
                request,
                'Duplicate attendance session or record prevented by database constraint.',
            )

    # Previous sessions filtered by authorized pairs + optional date/subject filters
    filter_date = request.GET.get('filter_date', '').strip()
    filter_subject = request.GET.get('filter_subject', '').strip()

    auth_q = Q()
    for cls, subj in pairs:
        auth_q |= Q(academic_class=cls, subject=subj)

    sessions_qs = AttendanceSession.objects.none()
    if pairs:
        sessions_qs = (
            AttendanceSession.objects.filter(auth_q)
            .select_related('subject', 'academic_class__department', 'created_by')
            .annotate(
                total_marked=Count('records'),
                present_count=Count(
                    'records', filter=Q(records__attendance_status=AttendanceRecord.Status.PRESENT)
                ),
                absent_count=Count(
                    'records', filter=Q(records__attendance_status=AttendanceRecord.Status.ABSENT)
                ),
            )
            .order_by('-session_date', '-session_number')
        )
        if filter_date:
            sessions_qs = sessions_qs.filter(session_date=filter_date)
        if filter_subject and filter_subject.isdigit():
            sessions_qs = sessions_qs.filter(subject_id=int(filter_subject))

    recent_sessions = []
    for s in sessions_qs[:30]:
        recent_sessions.append(
            {
                'session': s,
                'percentage': calculate_percentage(s.present_count, s.total_marked),
            }
        )

    authorized_subjects = sorted({subj for _, subj in pairs}, key=lambda x: x.subject_code)

    return render(
        request,
        'attendance/manage.html',
        {
            'pair_choices': pair_choices,
            'selected_key': selected_key,
            'selected_class': selected_class,
            'selected_subject': selected_subject,
            'session_date_str': session_date_str,
            'session_number_str': session_number_str,
            'students': students,
            'recent_sessions': recent_sessions,
            'authorized_subjects': authorized_subjects,
            'filter_date': filter_date,
            'filter_subject': filter_subject,
        },
    )


@role_required('STAFF', 'ADMIN')
def attendance_edit_session_view(request, pk):
    """Correct attendance records for a previously recorded session (authorization enforced)."""
    session = get_object_or_404(
        AttendanceSession.objects.select_related('subject', 'academic_class__department', 'created_by'),
        pk=pk,
    )
    if not is_authorized_for_attendance(request.user, session.academic_class_id, session.subject_id):
        raise PermissionDenied('You are not authorized to edit attendance for this class/subject.')

    records = list(
        session.records.select_related('student', 'marked_by').order_by('student__student_id')
    )

    if request.method == 'POST':
        session.topic = (request.POST.get('topic') or '').strip()
        session.save(update_fields=['topic'])

        changes = 0
        with transaction.atomic():
            for rec in records:
                new_status = request.POST.get(f'status_{rec.student_id}', rec.attendance_status)
                new_remarks = (request.POST.get(f'remarks_{rec.student_id}') or '').strip()
                if new_status in (AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.ABSENT):
                    if rec.attendance_status != new_status or rec.remarks != new_remarks:
                        rec.attendance_status = new_status
                        rec.remarks = new_remarks
                        rec.marked_by = request.user
                        rec.save()
                        changes += 1

            log_audit(
                request.user,
                'UPDATE_ATTENDANCE',
                'AttendanceSession',
                session.pk,
                f'Updated attendance session {session} ({changes} student record(s) modified).',
            )
        messages.success(
            request,
            f'Attendance updated ({changes} change(s) saved). Student percentages have been recalculated.',
        )
        return redirect('attendance:manage')

    return render(
        request,
        'attendance/edit_session.html',
        {'session': session, 'records': records},
    )
