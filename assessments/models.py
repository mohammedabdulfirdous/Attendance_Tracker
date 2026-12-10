from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from academics.models import Subject
from students.models import StudentProfile


class Assessment(models.Model):
    """Configurable assessment component for a subject (e.g., Internal Test 1, Assignment)."""

    class AssessmentType(models.TextChoices):
        INTERNAL_TEST = 'INTERNAL_TEST', 'Internal Test'
        ASSIGNMENT = 'ASSIGNMENT', 'Assignment'
        LAB = 'LAB', 'Lab Evaluation'
        QUIZ = 'QUIZ', 'Quiz / Seminar'
        OTHER = 'OTHER', 'Other Assessment'

    class PublicationStatus(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft (Unpublished)'
        PUBLISHED = 'PUBLISHED', 'Published'

    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name='assessments',
    )
    assessment_name = models.CharField(max_length=100)
    assessment_type = models.CharField(
        max_length=20,
        choices=AssessmentType.choices,
        default=AssessmentType.INTERNAL_TEST,
    )
    maximum_marks = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('1.00')), MaxValueValidator(Decimal('500.00'))],
    )
    weightage_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
        help_text='Percentage weightage (0-100) used when calculation method is Weighted Percentage.',
    )
    contributes_to_final = models.BooleanField(default=True)
    publication_status = models.CharField(
        max_length=15,
        choices=PublicationStatus.choices,
        default=PublicationStatus.DRAFT,
        db_index=True,
    )
    display_order = models.PositiveSmallIntegerField(default=1)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_assessments',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'assessments'
        ordering = ['subject__subject_code', 'display_order', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['subject', 'assessment_name'],
                name='unique_assessment_name_per_subject',
            )
        ]

    def clean(self):
        self.assessment_name = (self.assessment_name or '').strip()
        if self.maximum_marks is not None and self.maximum_marks <= 0:
            raise ValidationError({'maximum_marks': 'Maximum marks must be greater than zero.'})
        if self.weightage_percentage is not None and (
            self.weightage_percentage < 0 or self.weightage_percentage > 100
        ):
            raise ValidationError(
                {'weightage_percentage': 'Weightage percentage must be between 0 and 100.'}
            )
        if self.subject_id and self.contributes_to_final:
            siblings = Assessment.objects.filter(
                subject_id=self.subject_id,
                contributes_to_final=True,
            )
            if self.pk:
                siblings = siblings.exclude(pk=self.pk)

            if self.subject.calculation_method == Subject.CalculationMethod.WEIGHTED_PERCENTAGE:
                total_weight = sum((s.weightage_percentage for s in siblings), Decimal('0.00')) + (
                    self.weightage_percentage or Decimal('0.00')
                )
                if total_weight > Decimal('100.00'):
                    raise ValidationError(
                        f'Total weightage for contributing assessments in {self.subject.subject_code} '
                        f'cannot exceed 100% (would become {total_weight}%).'
                    )
            elif self.subject.calculation_method == Subject.CalculationMethod.DIRECT_SUM:
                total_max = sum((s.maximum_marks for s in siblings), Decimal('0.00')) + (
                    self.maximum_marks or Decimal('0.00')
                )
                if total_max > self.subject.maximum_internal_marks:
                    raise ValidationError(
                        f'For Direct Sum subjects, total maximum marks of contributing assessments '
                        f'({total_max}) cannot exceed the subject maximum internal marks '
                        f'({self.subject.maximum_internal_marks}).'
                    )

    def __str__(self):
        return f'{self.subject.subject_code} - {self.assessment_name} (Max {self.maximum_marks})'


class InternalMark(models.Model):
    """Stores marks obtained by a student in a specific subject assessment."""

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='internal_marks',
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name='internal_marks',
    )
    assessment = models.ForeignKey(
        Assessment,
        on_delete=models.PROTECT,
        related_name='internal_marks',
    )
    marks_obtained = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='entered_internal_marks',
    )
    entered_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    publication_status = models.CharField(
        max_length=15,
        choices=Assessment.PublicationStatus.choices,
        default=Assessment.PublicationStatus.DRAFT,
        db_index=True,
    )

    class Meta:
        db_table = 'internal_marks'
        ordering = ['student__student_id', 'assessment__display_order']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'assessment'],
                name='unique_student_assessment_mark',
            )
        ]
        indexes = [
            models.Index(fields=['student', 'subject', 'publication_status']),
            models.Index(fields=['subject', 'assessment', 'publication_status']),
        ]

    def clean(self):
        if self.assessment_id and self.subject_id and self.assessment.subject_id != self.subject_id:
            raise ValidationError('Selected assessment does not belong to the selected subject.')
        if self.marks_obtained is not None:
            if self.marks_obtained < Decimal('0.00'):
                raise ValidationError({'marks_obtained': 'Marks cannot be negative.'})
            if self.assessment_id and self.marks_obtained > self.assessment.maximum_marks:
                raise ValidationError(
                    {
                        'marks_obtained': (
                            f'Marks ({self.marks_obtained}) cannot exceed maximum marks '
                            f'({self.assessment.maximum_marks}) for {self.assessment.assessment_name}.'
                        )
                    }
                )

    def save(self, *args, **kwargs):
        if self.assessment_id and not self.subject_id:
            self.subject_id = self.assessment.subject_id
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f'{self.student.student_id} | {self.assessment.assessment_name}: '
            f'{self.marks_obtained}/{self.assessment.maximum_marks}'
        )


class MarkChangeHistory(models.Model):
    """Immutable audit trail preserving previous values whenever an InternalMark is modified."""

    internal_mark = models.ForeignKey(
        InternalMark,
        on_delete=models.CASCADE,
        related_name='change_history',
    )
    previous_marks = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    updated_marks = models.DecimalField(max_digits=6, decimal_places=2)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='mark_changes',
    )
    change_reason = models.TextField(blank=True, default='')
    changed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'mark_change_history'
        ordering = ['-changed_at']

    def __str__(self):
        return (
            f'{self.internal_mark.student.student_id} | '
            f'{self.previous_marks} -> {self.updated_marks}'
        )
