from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from academics.models import AcademicClass, Subject, log_audit
from assessments.models import Assessment, InternalMark, MarkChangeHistory
from assessments.services import (
    calculate_student_subject_internal_marks,
    validate_subject_assessment_rules,
)
from staff.models import SubjectHandlerAssignment
from students.models import StudentProfile, StudentSubjectEnrollment


def get_authorized_mark_assignments(user):
    """Return active (subject, academic_class) pairs user can manage marks for."""
    if user.is_admin_role:
        pairs = []
        for cls in AcademicClass.objects.select_related('department').filter(is_active=True):
            for subj in Subject.objects.filter(
                department=cls.department, semester=cls.semester, is_active=True
            ):
                pairs.append((subj, cls))
        return pairs

    if not user.is_staff_role or not hasattr(user, 'staff_profile'):
        return []

    assignments = (
        SubjectHandlerAssignment.objects.filter(staff=user.staff_profile, is_active=True)
        .select_related('subject__department', 'academic_class__department')
        .order_by('subject__subject_code', 'academic_class__section')
    )
    return [(a.subject, a.academic_class) for a in assignments]


def is_authorized_for_marks(user, subject_id, academic_class_id):
    if user.is_admin_role:
        return True
    if not user.is_staff_role or not hasattr(user, 'staff_profile'):
        return False
    return SubjectHandlerAssignment.objects.filter(
        staff=user.staff_profile,
        subject_id=subject_id,
        academic_class_id=academic_class_id,
        is_active=True,
    ).exists()


def can_modify_published_mark(user):
    if user.is_admin_role:
        return True
    if user.is_staff_role and hasattr(user, 'staff_profile'):
        return bool(user.staff_profile.can_edit_published_marks)
    return False


@role_required('STAFF', 'ADMIN')
def marks_entry_view(request):
    """
    Internal Marks Entry for authorized Subject Handlers (and Admin).
    Supports entering marks for individual students or all students in a structured table,
    strictly validates 0 <= marks <= maximum_marks, preserves audit history on updates,
    and requires authorization + change reason to edit already-published marks.
    """
    pairs = get_authorized_mark_assignments(request.user)
    if not pairs and not request.user.is_admin_role:
        messages.warning(
            request,
            'Access denied: You have no active Subject Handler assignments for internal marks entry.',
        )
        return redirect('staff:dashboard')

    pair_choices = [
        {
            'key': f'{subj.id}:{cls.id}',
            'subject': subj,
            'academic_class': cls,
            'label': f'{subj.subject_code} ({subj.subject_name}) — {cls.label}',
        }
        for subj, cls in pairs
    ]

    selected_key = request.POST.get('pair_key') or request.GET.get('pair_key')
    if not selected_key and pair_choices:
        sid = request.GET.get('subject_id')
        cid = request.GET.get('class_id')
        if sid and cid and f'{sid}:{cid}' in {p['key'] for p in pair_choices}:
            selected_key = f'{sid}:{cid}'
        else:
            selected_key = pair_choices[0]['key']

    selected_subject = None
    selected_class = None
    if selected_key and ':' in selected_key:
        sid_str, cid_str = selected_key.split(':', 1)
        if sid_str.isdigit() and cid_str.isdigit():
            sid, cid = int(sid_str), int(cid_str)
            if not is_authorized_for_marks(request.user, sid, cid):
                raise PermissionDenied('You are not authorized to manage marks for this subject/class.')
            selected_subject = get_object_or_404(Subject, pk=sid)
            selected_class = get_object_or_404(AcademicClass, pk=cid)

    assessments = (
        list(selected_subject.assessments.order_by('display_order', 'id'))
        if selected_subject
        else []
    )
    selected_assessment_id = request.POST.get('assessment_id') or request.GET.get('assessment_id')
    selected_assessment = None
    if assessments:
        if selected_assessment_id and selected_assessment_id.isdigit():
            selected_assessment = next((a for a in assessments if a.id == int(selected_assessment_id)), assessments[0])
        else:
            selected_assessment = assessments[0]

    students = []
    if selected_subject and selected_class:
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

    if request.method == 'POST' and selected_subject and selected_class and selected_assessment:
        allowed_student_ids = {s.id for s in students}
        change_reason = (request.POST.get('change_reason') or '').strip()
        single_student_id = request.POST.get('single_student_id')
        target_students = (
            [s for s in students if str(s.id) == single_student_id]
            if single_student_id
            else students
        )

        saved_count = 0
        validation_errors = []

        with transaction.atomic():
            for student in target_students:
                if student.id not in allowed_student_ids:
                    validation_errors.append(f'Student {student.student_id} is not enrolled in this group.')
                    continue

                raw_val = (request.POST.get(f'marks_{student.id}') or '').strip()
                if raw_val == '':
                    continue

                try:
                    marks_dec = Decimal(raw_val)
                except InvalidOperation:
                    validation_errors.append(
                        f'{student.student_id}: "{raw_val}" is not a valid numeric mark.'
                    )
                    continue

                if marks_dec < Decimal('0.00'):
                    validation_errors.append(f'{student.student_id}: Marks cannot be negative.')
                    continue
                if marks_dec > selected_assessment.maximum_marks:
                    validation_errors.append(
                        f'{student.student_id}: Marks ({marks_dec}) exceed maximum '
                        f'({selected_assessment.maximum_marks}).'
                    )
                    continue

                existing = InternalMark.objects.filter(
                    student=student, assessment=selected_assessment
                ).first()

                if existing:
                    if existing.marks_obtained == marks_dec:
                        continue
                    # Published mark correction policy check
                    if existing.publication_status == Assessment.PublicationStatus.PUBLISHED:
                        if not can_modify_published_mark(request.user):
                            validation_errors.append(
                                f'{student.student_id}: Cannot modify an already-published mark without '
                                f'administrator authorization.'
                            )
                            continue
                        if not change_reason:
                            validation_errors.append(
                                f'{student.student_id}: A change reason is required to modify a published mark.'
                            )
                            continue

                    prev_val = existing.marks_obtained
                    existing.marks_obtained = marks_dec
                    existing.entered_by = request.user
                    try:
                        existing.save()
                    except ValidationError as exc:
                        validation_errors.append(f'{student.student_id}: {exc}')
                        continue

                    MarkChangeHistory.objects.create(
                        internal_mark=existing,
                        previous_marks=prev_val,
                        updated_marks=marks_dec,
                        changed_by=request.user,
                        change_reason=change_reason or 'Updated draft mark',
                    )
                    log_audit(
                        request.user,
                        'UPDATE_INTERNAL_MARK',
                        'InternalMark',
                        existing.pk,
                        f'Updated {student.student_id} {selected_subject.subject_code} '
                        f'{selected_assessment.assessment_name}: {prev_val} -> {marks_dec}. '
                        f'Reason: {change_reason or "Draft update"}',
                    )
                    saved_count += 1
                else:
                    new_mark = InternalMark(
                        student=student,
                        subject=selected_subject,
                        assessment=selected_assessment,
                        marks_obtained=marks_dec,
                        entered_by=request.user,
                        publication_status=Assessment.PublicationStatus.DRAFT,
                    )
                    try:
                        new_mark.save()
                    except ValidationError as exc:
                        validation_errors.append(f'{student.student_id}: {exc}')
                        continue

                    MarkChangeHistory.objects.create(
                        internal_mark=new_mark,
                        previous_marks=None,
                        updated_marks=marks_dec,
                        changed_by=request.user,
                        change_reason='Initial mark entry',
                    )
                    log_audit(
                        request.user,
                        'ENTER_INTERNAL_MARK',
                        'InternalMark',
                        new_mark.pk,
                        f'Entered mark {marks_dec}/{selected_assessment.maximum_marks} for '
                        f'{student.student_id} in {selected_subject.subject_code} ({selected_assessment.assessment_name}).',
                    )
                    saved_count += 1

        if saved_count:
            messages.success(
                request,
                f'Saved {saved_count} mark record(s) for {selected_assessment.assessment_name}. '
                f'Use "Preview & Publish" when ready to release marks to students.',
            )
        for err in validation_errors[:6]:
            messages.error(request, err)

        return redirect(
            f'{request.path}?pair_key={selected_key}&assessment_id={selected_assessment.id}'
        )

    # Build table rows with existing mark & live computed final internal marks
    existing_marks_map = {}
    if selected_assessment:
        for m in InternalMark.objects.filter(
            assessment=selected_assessment, student__in=students
        ).select_related('entered_by'):
            existing_marks_map[m.student_id] = m

    student_rows = []
    has_published_marks = False
    for student in students:
        mark_obj = existing_marks_map.get(student.id)
        if mark_obj and mark_obj.publication_status == Assessment.PublicationStatus.PUBLISHED:
            has_published_marks = True
        calc = (
            calculate_student_subject_internal_marks(student, selected_subject, published_only=False)
            if selected_subject
            else None
        )
        student_rows.append(
            {
                'student': student,
                'mark': mark_obj,
                'calc': calc,
            }
        )

    validation = validate_subject_assessment_rules(selected_subject) if selected_subject else None

    return render(
        request,
        'assessments/marks_entry.html',
        {
            'pair_choices': pair_choices,
            'selected_key': selected_key,
            'selected_subject': selected_subject,
            'selected_class': selected_class,
            'assessments': assessments,
            'selected_assessment': selected_assessment,
            'student_rows': student_rows,
            'has_published_marks': has_published_marks,
            'can_edit_published': can_modify_published_mark(request.user),
            'validation': validation,
        },
    )


@role_required('STAFF', 'ADMIN')
def marks_preview_publish_view(request, subject_id, class_id):
    """Preview calculated internal marks for a subject/class before publishing to students."""
    if not is_authorized_for_marks(request.user, subject_id, class_id):
        raise PermissionDenied('You are not authorized to preview or publish marks for this subject/class.')

    subject = get_object_or_404(Subject.objects.select_related('department'), pk=subject_id)
    academic_class = get_object_or_404(AcademicClass.objects.select_related('department'), pk=class_id)
    assessments = list(subject.assessments.order_by('display_order', 'id'))

    students = list(
        StudentProfile.objects.filter(
            enrollments__subject=subject,
            enrollments__academic_class=academic_class,
            enrollments__enrollment_status=StudentSubjectEnrollment.Status.ACTIVE,
            user__is_active=True,
        )
        .distinct()
        .order_by('student_id')
    )
    if not students:
        students = list(
            StudentProfile.objects.filter(academic_class=academic_class, user__is_active=True).order_by(
                'student_id'
            )
        )

    preview_rows = [
        {
            'student': student,
            'calc': calculate_student_subject_internal_marks(student, subject, published_only=False),
        }
        for student in students
    ]
    validation = validate_subject_assessment_rules(subject)

    return render(
        request,
        'assessments/preview_publish.html',
        {
            'subject': subject,
            'academic_class': academic_class,
            'assessments': assessments,
            'preview_rows': preview_rows,
            'validation': validation,
        },
    )


@role_required('STAFF', 'ADMIN')
@require_POST
def publish_marks_action_view(request, subject_id, class_id):
    """Publish either a specific assessment or all assessments' marks for a subject/class."""
    if not is_authorized_for_marks(request.user, subject_id, class_id):
        raise PermissionDenied('You are not authorized to publish marks for this subject/class.')

    subject = get_object_or_404(Subject, pk=subject_id)
    academic_class = get_object_or_404(AcademicClass, pk=class_id)
    assessment_id = request.POST.get('assessment_id')

    student_ids = list(
        StudentProfile.objects.filter(
            enrollments__subject=subject,
            enrollments__academic_class=academic_class,
            enrollments__enrollment_status=StudentSubjectEnrollment.Status.ACTIVE,
        ).values_list('id', flat=True)
    )
    if not student_ids:
        student_ids = list(
            StudentProfile.objects.filter(academic_class=academic_class).values_list('id', flat=True)
        )

    with transaction.atomic():
        if assessment_id and assessment_id.isdigit():
            assessment = get_object_or_404(Assessment, pk=int(assessment_id), subject=subject)
            assessment.publication_status = Assessment.PublicationStatus.PUBLISHED
            assessment.save(update_fields=['publication_status'])
            updated = InternalMark.objects.filter(
                subject=subject,
                assessment=assessment,
                student_id__in=student_ids,
            ).update(publication_status=Assessment.PublicationStatus.PUBLISHED)
            desc = (
                f'Published "{assessment.assessment_name}" for {subject.subject_code} '
                f'({academic_class.label}) — {updated} mark(s) made visible to students.'
            )
        else:
            subject.assessments.update(publication_status=Assessment.PublicationStatus.PUBLISHED)
            updated = InternalMark.objects.filter(
                subject=subject,
                student_id__in=student_ids,
            ).update(publication_status=Assessment.PublicationStatus.PUBLISHED)
            desc = (
                f'Published all internal marks for {subject.subject_code} '
                f'({academic_class.label}) — {updated} mark(s) made visible to students.'
            )

        log_audit(request.user, 'PUBLISH_MARKS', 'Subject', subject.pk, desc)

    messages.success(request, desc)
    return redirect('assessments:preview_publish', subject_id=subject.pk, class_id=academic_class.pk)


@role_required('STAFF', 'ADMIN')
def mark_history_view(request, mark_id):
    """Display immutable MarkChangeHistory for an InternalMark."""
    mark = get_object_or_404(
        InternalMark.objects.select_related(
            'student__academic_class', 'subject', 'assessment', 'entered_by'
        ),
        pk=mark_id,
    )
    if not request.user.is_admin_role:
        cls_id = mark.student.academic_class_id
        if not cls_id or not is_authorized_for_marks(request.user, mark.subject_id, cls_id):
            raise PermissionDenied('You are not authorized to view change history for this mark.')

    history = mark.change_history.select_related('changed_by').order_by('-changed_at')
    return render(
        request,
        'assessments/mark_history.html',
        {'mark': mark, 'history': history},
    )
