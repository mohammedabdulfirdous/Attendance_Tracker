from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from academics.models import AcademicClass, Subject
from students.models import StudentProfile


class AttendanceSession(models.Model):
    """Represents one conducted class session for a subject and academic class."""

    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name='attendance_sessions',
    )
    academic_class = models.ForeignKey(
        AcademicClass,
        on_delete=models.PROTECT,
        related_name='attendance_sessions',
    )
    session_date = models.DateField(db_index=True)
    session_number = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text='Period / Session number on the selected date (e.g., 1, 2, 3).',
    )
    topic = models.CharField(max_length=200, blank=True, default='')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_attendance_sessions',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'attendance_sessions'
        ordering = ['-session_date', '-session_number', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['subject', 'academic_class', 'session_date', 'session_number'],
                name='unique_attendance_session_per_slot',
            )
        ]
        indexes = [
            models.Index(fields=['academic_class', 'subject', 'session_date']),
        ]

    def __str__(self):
        return (
            f'{self.subject.subject_code} | {self.academic_class.label} | '
            f'{self.session_date} (Session {self.session_number})'
        )


class AttendanceRecord(models.Model):
    """Individual student attendance record for a conducted AttendanceSession."""

    class Status(models.TextChoices):
        PRESENT = 'PRESENT', 'Present'
        ABSENT = 'ABSENT', 'Absent'

    attendance_session = models.ForeignKey(
        AttendanceSession,
        on_delete=models.CASCADE,
        related_name='records',
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='attendance_records',
    )
    attendance_status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PRESENT,
        db_index=True,
    )
    remarks = models.CharField(max_length=200, blank=True, default='')
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='marked_attendance_records',
    )
    marked_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'attendance_records'
        ordering = ['-attendance_session__session_date', 'student__student_id']
        constraints = [
            models.UniqueConstraint(
                fields=['attendance_session', 'student'],
                name='unique_student_attendance_per_session',
            )
        ]
        indexes = [
            models.Index(fields=['student', 'attendance_status']),
            models.Index(fields=['attendance_session', 'attendance_status']),
        ]

    def __str__(self):
        return f'{self.student.student_id} - {self.attendance_status} ({self.attendance_session.session_date})'
