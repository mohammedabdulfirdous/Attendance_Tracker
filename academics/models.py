from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Department(models.Model):
    """Engineering college academic department (e.g., CSE, ECE, MECH)."""

    department_code = models.CharField(max_length=20, unique=True, db_index=True)
    department_name = models.CharField(max_length=150)

    class Meta:
        db_table = 'departments'
        ordering = ['department_code']

    def save(self, *args, **kwargs):
        self.department_code = self.department_code.strip().upper()
        self.department_name = self.department_name.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.department_code} - {self.department_name}'


class AcademicClass(models.Model):
    """Identifies a specific class group within a department and academic period."""

    YEAR_CHOICES = [
        (1, '1st Year'),
        (2, '2nd Year'),
        (3, '3rd Year'),
        (4, '4th Year'),
    ]
    SEMESTER_CHOICES = [(i, f'Semester {i}') for i in range(1, 9)]

    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='classes',
    )
    year_of_study = models.PositiveSmallIntegerField(choices=YEAR_CHOICES, db_index=True)
    section = models.CharField(max_length=10, db_index=True)
    semester = models.PositiveSmallIntegerField(choices=SEMESTER_CHOICES, db_index=True)
    academic_year = models.CharField(max_length=20, db_index=True)  # e.g., "2025-2026"
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = 'academic_classes'
        ordering = ['-academic_year', 'department__department_code', 'year_of_study', 'section']
        constraints = [
            models.UniqueConstraint(
                fields=['department', 'year_of_study', 'section', 'semester', 'academic_year'],
                name='unique_academic_class_period',
            )
        ]

    def clean(self):
        self.section = (self.section or '').strip().upper()
        self.academic_year = (self.academic_year or '').strip()
        # Validate semester fits year_of_study (optional consistency guard)
        if self.year_of_study and self.semester:
            expected_sems = (self.year_of_study * 2 - 1, self.year_of_study * 2)
            if self.semester not in expected_sems:
                raise ValidationError(
                    f'Year {self.year_of_study} should correspond to Semester '
                    f'{expected_sems[0]} or {expected_sems[1]}.'
                )

    def save(self, *args, **kwargs):
        self.section = self.section.strip().upper()
        self.academic_year = self.academic_year.strip()
        super().save(*args, **kwargs)

    @property
    def label(self):
        return (
            f'{self.department.department_code} - Year {self.year_of_study} '
            f'Sec {self.section} (Sem {self.semester})'
        )

    def __str__(self):
        return f'{self.label} [{self.academic_year}]'


class Subject(models.Model):
    """Academic subject with configurable internal marks calculation rules."""

    class CalculationMethod(models.TextChoices):
        WEIGHTED_PERCENTAGE = 'WEIGHTED_PERCENTAGE', 'Weighted Percentage of Assessments'
        DIRECT_SUM = 'DIRECT_SUM', 'Direct Sum of Contributing Assessments'
        SCALED_SUM = 'SCALED_SUM', 'Scaled Sum to Final Maximum'

    class MissingMarkPolicy(models.TextChoices):
        EXCLUDE_PENDING = 'EXCLUDE_PENDING', 'Exclude Pending / Show Provisional'
        MARK_INCOMPLETE = 'MARK_INCOMPLETE', 'Mark Final as Incomplete Until All Published'
        TREAT_AS_ZERO = 'TREAT_AS_ZERO', 'Treat Missing Marks as Zero'

    class RoundingRule(models.TextChoices):
        TWO_DECIMALS = 'TWO_DECIMALS', 'Two Decimal Places (e.g., 34.25)'
        NEAREST_INT = 'NEAREST_INT', 'Round to Nearest Whole Number'
        CEIL = 'CEIL', 'Round Up (Ceiling)'
        FLOOR = 'FLOOR', 'Round Down (Floor)'

    subject_code = models.CharField(max_length=25, unique=True, db_index=True)
    subject_name = models.CharField(max_length=180)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='subjects',
    )
    year_of_study = models.PositiveSmallIntegerField(
        choices=AcademicClass.YEAR_CHOICES,
        default=1,
        db_index=True,
    )
    semester = models.PositiveSmallIntegerField(
        choices=AcademicClass.SEMESTER_CHOICES,
        db_index=True,
    )
    applicable_sections = models.CharField(
        max_length=50,
        default='ALL',
        help_text='Use ALL or comma-separated sections such as A,B',
    )
    maximum_internal_marks = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=Decimal('40.00'),
        validators=[MinValueValidator(Decimal('1.00')), MaxValueValidator(Decimal('500.00'))],
    )
    calculation_method = models.CharField(
        max_length=25,
        choices=CalculationMethod.choices,
        default=CalculationMethod.WEIGHTED_PERCENTAGE,
    )
    missing_mark_policy = models.CharField(
        max_length=20,
        choices=MissingMarkPolicy.choices,
        default=MissingMarkPolicy.EXCLUDE_PENDING,
    )
    rounding_rule = models.CharField(
        max_length=15,
        choices=RoundingRule.choices,
        default=RoundingRule.TWO_DECIMALS,
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = 'subjects'
        ordering = ['department__department_code', 'semester', 'subject_code']
        indexes = [
            models.Index(fields=['department', 'semester', 'is_active']),
        ]

    def save(self, *args, **kwargs):
        self.subject_code = self.subject_code.strip().upper()
        self.subject_name = self.subject_name.strip()
        self.applicable_sections = (self.applicable_sections or 'ALL').strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.subject_code} - {self.subject_name}'


class CollegeSettings(models.Model):
    """Global configurable attendance thresholds and academic defaults."""

    class OverallAttendanceMethod(models.TextChoices):
        TOTAL_CLASSES = 'TOTAL_CLASSES', 'Total Attended / Total Conducted (Recommended)'
        SUBJECT_AVERAGE = 'SUBJECT_AVERAGE', 'Average of Subject Percentages'

    college_name = models.CharField(
        max_length=200,
        default='Apex Engineering College',
    )
    minimum_attendance_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('75.00'),
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
        help_text='Attendance below this percentage is flagged as Low Attendance (soft red).',
    )
    warning_attendance_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('85.00'),
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
        help_text='Attendance between minimum and this threshold requires attention (light orange).',
    )
    academic_year = models.CharField(max_length=20, default='2025-2026')
    default_final_internal_maximum = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=Decimal('40.00'),
        validators=[MinValueValidator(Decimal('1.00')), MaxValueValidator(Decimal('500.00'))],
    )
    overall_attendance_method = models.CharField(
        max_length=20,
        choices=OverallAttendanceMethod.choices,
        default=OverallAttendanceMethod.TOTAL_CLASSES,
    )
    default_rounding_rule = models.CharField(
        max_length=15,
        choices=Subject.RoundingRule.choices,
        default=Subject.RoundingRule.TWO_DECIMALS,
    )
    allow_multiple_class_incharges = models.BooleanField(
        default=False,
        help_text='Allow more than one active class incharge per class and academic period.',
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_college_settings',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'college_settings'
        verbose_name = 'College Settings'
        verbose_name_plural = 'College Settings'

    def clean(self):
        if self.warning_attendance_percentage < self.minimum_attendance_percentage:
            raise ValidationError(
                'Warning attendance threshold must be greater than or equal to minimum attendance threshold.'
            )

    @classmethod
    def get_settings(cls):
        obj = cls.objects.order_by('id').first()
        if obj is None:
            obj = cls.objects.create()
        return obj

    def __str__(self):
        return f'{self.college_name} ({self.academic_year})'


class AuditLog(models.Model):
    """Tracks critical academic, attendance, marks, and assignment actions."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    action = models.CharField(max_length=60, db_index=True)
    affected_model = models.CharField(max_length=80, db_index=True)
    affected_record_id = models.CharField(max_length=64, blank=True, default='')
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    description = models.TextField()

    class Meta:
        db_table = 'audit_logs'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['affected_model', 'timestamp']),
            models.Index(fields=['action', 'timestamp']),
        ]

    def __str__(self):
        actor = self.user.username if self.user else 'system'
        return f'[{self.timestamp:%Y-%m-%d %H:%M}] {actor} - {self.action} ({self.affected_model})'


def log_audit(user, action, affected_model, affected_record_id='', description=''):
    """Convenience helper to write an AuditLog entry safely."""
    try:
        AuditLog.objects.create(
            user=user if (user and getattr(user, 'is_authenticated', False)) else None,
            action=action,
            affected_model=affected_model,
            affected_record_id=str(affected_record_id or ''),
            description=description,
        )
    except Exception:
        # Never crash core flows if logging fails before migrations
        pass
