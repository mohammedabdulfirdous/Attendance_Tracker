"""
Attendance calculation and analytics business logic.

Formula:
    Attendance Percentage = (Number of Classes Attended / Total Conducted Classes) * 100

Guards against division by zero when no classes have been conducted.
Uses configurable thresholds from CollegeSettings.
"""

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from django.db.models import Count, Q

from academics.models import CollegeSettings
from attendance.models import AttendanceRecord, AttendanceSession
from students.models import StudentProfile, StudentSubjectEnrollment


def round_pct(value):
    return value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def calculate_percentage(attended, conducted):
    """Return Decimal percentage rounded to 2 decimals, or None if conducted == 0."""
    if not conducted or conducted <= 0:
        return None
    pct = (Decimal(attended) / Decimal(conducted)) * Decimal('100')
    return round_pct(pct)


def classify_attendance_status(percentage, settings_obj=None):
    """
    Classify attendance status using configurable CollegeSettings thresholds:
      - SATISFACTORY (green)  : >= warning_attendance_percentage
      - ATTENTION    (orange) : minimum_attendance_percentage <= pct < warning_attendance_percentage
      - LOW          (red)    : < minimum_attendance_percentage
      - NO_DATA      (muted)  : No classes conducted yet
    """
    if settings_obj is None:
        settings_obj = CollegeSettings.get_settings()

    if percentage is None:
        return {
            'code': 'NO_DATA',
            'label': 'No Classes Yet',
            'css_class': 'badge-neutral',
            'is_low': False,
        }

    pct = Decimal(str(percentage))
    if pct >= settings_obj.warning_attendance_percentage:
        return {
            'code': 'SATISFACTORY',
            'label': 'Satisfactory',
            'css_class': 'badge-success',
            'is_low': False,
        }
    if pct >= settings_obj.minimum_attendance_percentage:
        return {
            'code': 'ATTENTION',
            'label': 'Needs Attention',
            'css_class': 'badge-warning',
            'is_low': False,
        }
    return {
        'code': 'LOW',
        'label': 'Low Attendance',
        'css_class': 'badge-danger',
        'is_low': True,
    }


def get_student_subject_attendance(student, subject, academic_year=None, settings_obj=None):
    """Calculate attendance statistics for one student in one subject."""
    if settings_obj is None:
        settings_obj = CollegeSettings.get_settings()

    qs = AttendanceRecord.objects.filter(
        student=student,
        attendance_session__subject=subject,
    )
    if academic_year:
        qs = qs.filter(attendance_session__academic_class__academic_year=academic_year)

    agg = qs.aggregate(
        conducted=Count('id'),
        attended=Count('id', filter=Q(attendance_status=AttendanceRecord.Status.PRESENT)),
        absent=Count('id', filter=Q(attendance_status=AttendanceRecord.Status.ABSENT)),
    )
    conducted = agg['conducted'] or 0
    attended = agg['attended'] or 0
    absent = agg['absent'] or 0
    percentage = calculate_percentage(attended, conducted)
    status = classify_attendance_status(percentage, settings_obj)

    return {
        'subject': subject,
        'conducted': conducted,
        'attended': attended,
        'absent': absent,
        'percentage': percentage,
        'status': status,
    }


def get_student_attendance_summary(student, settings_obj=None):
    """
    Calculate complete attendance overview for a student across all enrolled active subjects.
    Overall percentage defaults to Total Attended / Total Conducted (unless college
    explicitly configures SUBJECT_AVERAGE).
    """
    if settings_obj is None:
        settings_obj = CollegeSettings.get_settings()

    enrollments = (
        StudentSubjectEnrollment.objects.filter(
            student=student,
            enrollment_status=StudentSubjectEnrollment.Status.ACTIVE,
        )
        .select_related('subject', 'academic_class')
        .order_by('subject__subject_code')
    )

    subject_rows = []
    total_conducted = 0
    total_attended = 0
    total_absent = 0
    valid_subject_pcts = []

    for enrollment in enrollments:
        row = get_student_subject_attendance(
            student=student,
            subject=enrollment.subject,
            academic_year=enrollment.academic_year,
            settings_obj=settings_obj,
        )
        row['enrollment'] = enrollment
        subject_rows.append(row)
        total_conducted += row['conducted']
        total_attended += row['attended']
        total_absent += row['absent']
        if row['percentage'] is not None:
            valid_subject_pcts.append(row['percentage'])

    # If a student has attendance records outside active enrollments, include fallback only if no enrollments exist
    if not subject_rows:
        agg = AttendanceRecord.objects.filter(student=student).aggregate(
            conducted=Count('id'),
            attended=Count('id', filter=Q(attendance_status=AttendanceRecord.Status.PRESENT)),
            absent=Count('id', filter=Q(attendance_status=AttendanceRecord.Status.ABSENT)),
        )
        total_conducted = agg['conducted'] or 0
        total_attended = agg['attended'] or 0
        total_absent = agg['absent'] or 0

    if settings_obj.overall_attendance_method == CollegeSettings.OverallAttendanceMethod.SUBJECT_AVERAGE:
        if valid_subject_pcts:
            overall_pct = round_pct(sum(valid_subject_pcts) / Decimal(len(valid_subject_pcts)))
        else:
            overall_pct = None
    else:
        overall_pct = calculate_percentage(total_attended, total_conducted)

    overall_status = classify_attendance_status(overall_pct, settings_obj)

    return {
        'total_conducted': total_conducted,
        'total_attended': total_attended,
        'total_absent': total_absent,
        'overall_percentage': overall_pct,
        'overall_status': overall_status,
        'subject_rows': subject_rows,
        'low_subjects': [r for r in subject_rows if r['status']['is_low']],
        'threshold_min': settings_obj.minimum_attendance_percentage,
        'threshold_warn': settings_obj.warning_attendance_percentage,
    }


def get_student_weekly_chart_data(student, subject_id=None, reference_date=None):
    """
    Build Chart.js-ready weekly attendance data showing days of the week (Mon-Sat / Sun)
    for the active week (or latest week that contains records if current week is empty).
    """
    qs = AttendanceRecord.objects.filter(student=student).select_related('attendance_session')
    if subject_id:
        qs = qs.filter(attendance_session__subject_id=subject_id)

    today = reference_date or date.today()
    # Find Monday of the week containing reference_date
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)

    week_qs = qs.filter(attendance_session__session_date__range=(monday, sunday))
    if not week_qs.exists():
        # Fall back to the week of the most recent attendance record so charts show real history
        latest = qs.order_by('-attendance_session__session_date').first()
        if latest:
            ref = latest.attendance_session.session_date
            monday = ref - timedelta(days=ref.weekday())
            sunday = monday + timedelta(days=6)
            week_qs = qs.filter(attendance_session__session_date__range=(monday, sunday))

    day_labels = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
    attended_counts = []
    absent_counts = []
    conducted_counts = []
    percentages = []
    dates_formatted = []

    records_by_date = {}
    for rec in week_qs:
        d = rec.attendance_session.session_date
        bucket = records_by_date.setdefault(d, {'present': 0, 'absent': 0})
        if rec.attendance_status == AttendanceRecord.Status.PRESENT:
            bucket['present'] += 1
        else:
            bucket['absent'] += 1

    for offset in range(6):
        day_date = monday + timedelta(days=offset)
        counts = records_by_date.get(day_date, {'present': 0, 'absent': 0})
        present = counts['present']
        absent = counts['absent']
        conducted = present + absent
        pct = float(calculate_percentage(present, conducted)) if conducted > 0 else 0.0
        attended_counts.append(present)
        absent_counts.append(absent)
        conducted_counts.append(conducted)
        percentages.append(pct)
        dates_formatted.append(day_date.strftime('%d %b'))

    return {
        'week_range': f'{monday.strftime("%d %b %Y")} - {(monday + timedelta(days=5)).strftime("%d %b %Y")}',
        'labels': [f'{lbl} ({dt})' for lbl, dt in zip(day_labels, dates_formatted)],
        'short_labels': day_labels,
        'attended': attended_counts,
        'absent': absent_counts,
        'conducted': conducted_counts,
        'percentages': percentages,
    }


def get_class_attendance_table(academic_class, subject_id=None, search_query='', low_only=False, settings_obj=None):
    """
    Build the Class Incharge student attendance table:
    Student ID | Student Name | Classes Conducted | Classes Attended | Attendance % | Status
    """
    if settings_obj is None:
        settings_obj = CollegeSettings.get_settings()

    students_qs = StudentProfile.objects.filter(
        academic_class=academic_class,
        user__is_active=True,
    ).select_related('user', 'department').order_by('student_id')

    if search_query:
        q = search_query.strip()
        students_qs = students_qs.filter(
            Q(student_id__icontains=q) | Q(full_name__icontains=q)
        )

    rec_filter = Q(attendance_records__attendance_session__academic_class=academic_class)
    if subject_id:
        rec_filter &= Q(attendance_records__attendance_session__subject_id=subject_id)

    annotated = students_qs.annotate(
        conducted=Count('attendance_records', filter=rec_filter),
        attended=Count(
            'attendance_records',
            filter=rec_filter & Q(attendance_records__attendance_status=AttendanceRecord.Status.PRESENT),
        ),
        absent=Count(
            'attendance_records',
            filter=rec_filter & Q(attendance_records__attendance_status=AttendanceRecord.Status.ABSENT),
        ),
    )

    rows = []
    total_conducted = 0
    total_attended = 0
    low_count = 0

    for student in annotated:
        pct = calculate_percentage(student.attended, student.conducted)
        status = classify_attendance_status(pct, settings_obj)
        total_conducted += student.conducted
        total_attended += student.attended
        if status['is_low']:
            low_count += 1
        if low_only and not status['is_low']:
            continue
        rows.append(
            {
                'student': student,
                'conducted': student.conducted,
                'attended': student.attended,
                'absent': student.absent,
                'percentage': pct,
                'status': status,
            }
        )

    class_avg_pct = calculate_percentage(total_attended, total_conducted)
    return {
        'rows': rows,
        'total_students': students_qs.count(),
        'class_percentage': class_avg_pct,
        'class_status': classify_attendance_status(class_avg_pct, settings_obj),
        'low_attendance_count': low_count,
    }


def get_daily_class_summary(academic_class, limit=10):
    """Return recent daily attendance summaries for a class."""
    sessions = (
        AttendanceSession.objects.filter(academic_class=academic_class)
        .select_related('subject', 'created_by')
        .annotate(
            total_marked=Count('records'),
            present_count=Count(
                'records',
                filter=Q(records__attendance_status=AttendanceRecord.Status.PRESENT),
            ),
            absent_count=Count(
                'records',
                filter=Q(records__attendance_status=AttendanceRecord.Status.ABSENT),
            ),
        )
        .order_by('-session_date', '-session_number')[:limit]
    )
    results = []
    for s in sessions:
        results.append(
            {
                'session': s,
                'total_marked': s.total_marked,
                'present_count': s.present_count,
                'absent_count': s.absent_count,
                'percentage': calculate_percentage(s.present_count, s.total_marked),
            }
        )
    return results
