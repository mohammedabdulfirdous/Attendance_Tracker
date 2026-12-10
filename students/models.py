from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from academics.models import AcademicClass, Department, Subject


class StudentProfile(models.Model):
    """Academic profile linked 1-to-1 with a Student User account."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='student_profile',
    )
    student_id = models.CharField(max_length=30, unique=True, db_index=True)
    full_name = models.CharField(max_length=150, db_index=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='students',
    )
    academic_class = models.ForeignKey(
        AcademicClass,
        on_delete=models.PROTECT,
        related_name='students',
        null=True,
        blank=True,
    )
    year_of_study = models.PositiveSmallIntegerField(
        choices=AcademicClass.YEAR_CHOICES,
        db_index=True,
    )
    section = models.CharField(max_length=10, db_index=True)
    semester = models.PositiveSmallIntegerField(
        choices=AcademicClass.SEMESTER_CHOICES,
        db_index=True,
    )
    academic_year = models.CharField(max_length=20, db_index=True)
    registered_email = models.EmailField(db_index=True)

    class Meta:
        db_table = 'student_profiles'
        ordering = ['student_id']
        indexes = [
            models.Index(fields=['department', 'year_of_study', 'section', 'semester']),
            models.Index(fields=['academic_year', 'department']),
        ]

    def clean(self):
        self.student_id = (self.student_id or '').strip().upper()
        self.section = (self.section or '').strip().upper()
        self.academic_year = (self.academic_year or '').strip()
        if self.academic_class:
            # Keep denormalized profile fields in sync with assigned AcademicClass
            self.department = self.academic_class.department
            self.year_of_study = self.academic_class.year_of_study
            self.section = self.academic_class.section
            self.semester = self.academic_class.semester
            self.academic_year = self.academic_class.academic_year

    def save(self, *args, **kwargs):
        self.student_id = self.student_id.strip().upper()
        self.section = self.section.strip().upper()
        self.academic_year = self.academic_year.strip()
        if self.registered_email:
            self.registered_email = self.registered_email.strip().lower()
        if self.academic_class:
            self.department = self.academic_class.department
            self.year_of_study = self.academic_class.year_of_study
            self.section = self.academic_class.section
            self.semester = self.academic_class.semester
            self.academic_year = self.academic_class.academic_year
        super().save(*args, **kwargs)

    @property
    def initials(self):
        parts = self.full_name.split()
        if len(parts) >= 2:
            return (parts[0][0] + parts[-1][0]).upper()
        return self.full_name[:2].upper()

    def __str__(self):
        return f'{self.student_id} - {self.full_name}'


class StudentSubjectEnrollment(models.Model):
    """Maps students to subjects for a specific academic class and academic year."""

    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        DROPPED = 'DROPPED', 'Dropped'
        COMPLETED = 'COMPLETED', 'Completed'

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='enrollments',
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name='student_enrollments',
    )
    academic_class = models.ForeignKey(
        AcademicClass,
        on_delete=models.PROTECT,
        related_name='student_enrollments',
    )
    academic_year = models.CharField(max_length=20, db_index=True)
    enrollment_status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    enrolled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'student_subject_enrollments'
        ordering = ['student__student_id', 'subject__subject_code']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'subject', 'academic_class', 'academic_year'],
                name='unique_student_subject_class_year',
            )
        ]
        indexes = [
            models.Index(fields=['academic_class', 'subject', 'enrollment_status']),
            models.Index(fields=['student', 'enrollment_status']),
        ]

    def clean(self):
        if self.academic_class and not self.academic_year:
            self.academic_year = self.academic_class.academic_year
        if self.enrollment_status == self.Status.ACTIVE:
            qs = StudentSubjectEnrollment.objects.filter(
                student=self.student,
                subject=self.subject,
                academic_year=self.academic_year,
                enrollment_status=self.Status.ACTIVE,
            )
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            if qs.exists():
                raise ValidationError(
                    'Student already has an active enrollment in this subject for this academic year.'
                )

    def save(self, *args, **kwargs):
        if self.academic_class and not self.academic_year:
            self.academic_year = self.academic_class.academic_year
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.student.student_id} -> {self.subject.subject_code} ({self.academic_year})'
