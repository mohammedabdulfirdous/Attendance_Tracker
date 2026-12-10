from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from academics.models import AcademicClass, CollegeSettings, Department, Subject


class StaffProfile(models.Model):
    """Profile linked 1-to-1 with a Staff User account."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='staff_profile',
    )
    staff_id = models.CharField(max_length=30, unique=True, db_index=True)
    full_name = models.CharField(max_length=150, db_index=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='staff_members',
    )
    designation = models.CharField(max_length=100, default='Assistant Professor')
    registered_email = models.EmailField(db_index=True)
    can_edit_published_marks = models.BooleanField(
        default=False,
        help_text='Allows staff member to correct published internal marks with mandatory audit reason.',
    )

    class Meta:
        db_table = 'staff_profiles'
        ordering = ['staff_id']
        indexes = [
            models.Index(fields=['department', 'designation']),
        ]

    def save(self, *args, **kwargs):
        self.staff_id = self.staff_id.strip().upper()
        self.full_name = self.full_name.strip()
        if self.registered_email:
            self.registered_email = self.registered_email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def is_class_incharge(self):
        return self.class_incharge_assignments.filter(is_active=True).exists()

    @property
    def is_subject_handler(self):
        return self.subject_handler_assignments.filter(is_active=True).exists()

    def __str__(self):
        return f'{self.staff_id} - {self.full_name}'


class ClassInchargeAssignment(models.Model):
    """Assigns a staff member as Class Incharge for an AcademicClass and academic year."""

    staff = models.ForeignKey(
        StaffProfile,
        on_delete=models.PROTECT,
        related_name='class_incharge_assignments',
    )
    academic_class = models.ForeignKey(
        AcademicClass,
        on_delete=models.PROTECT,
        related_name='incharge_assignments',
    )
    academic_year = models.CharField(max_length=20, db_index=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_class_incharges',
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = 'class_incharge_assignments'
        ordering = ['-assigned_at']
        indexes = [
            models.Index(fields=['academic_class', 'academic_year', 'is_active']),
            models.Index(fields=['staff', 'is_active']),
        ]

    def clean(self):
        if self.academic_class and not self.academic_year:
            self.academic_year = self.academic_class.academic_year
        if self.is_active and self.academic_class_id:
            settings_obj = CollegeSettings.get_settings()
            # Always prevent duplicate active assignment of the same staff to same class
            dup_same = ClassInchargeAssignment.objects.filter(
                staff=self.staff,
                academic_class=self.academic_class,
                academic_year=self.academic_year,
                is_active=True,
            )
            if self.pk:
                dup_same = dup_same.exclude(pk=self.pk)
            if dup_same.exists():
                raise ValidationError(
                    f'{self.staff.full_name} is already an active class incharge for this class.'
                )

            if not settings_obj.allow_multiple_class_incharges:
                conflict = ClassInchargeAssignment.objects.filter(
                    academic_class=self.academic_class,
                    academic_year=self.academic_year,
                    is_active=True,
                )
                if self.pk:
                    conflict = conflict.exclude(pk=self.pk)
                if conflict.exists():
                    existing = conflict.select_related('staff').first()
                    raise ValidationError(
                        f'Conflict: {existing.staff.full_name} is already assigned as active '
                        f'Class Incharge for {self.academic_class}. Deactivate the existing '
                        f'assignment first or enable multiple class incharges in Settings.'
                    )

    def save(self, *args, **kwargs):
        if self.academic_class and not self.academic_year:
            self.academic_year = self.academic_class.academic_year
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.staff.full_name} -> {self.academic_class}'


class SubjectHandlerAssignment(models.Model):
    """Assigns a staff member as Subject Handler for a subject + class group."""

    staff = models.ForeignKey(
        StaffProfile,
        on_delete=models.PROTECT,
        related_name='subject_handler_assignments',
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name='handler_assignments',
    )
    academic_class = models.ForeignKey(
        AcademicClass,
        on_delete=models.PROTECT,
        related_name='subject_handler_assignments',
    )
    academic_year = models.CharField(max_length=20, db_index=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_subject_handlers',
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = 'subject_handler_assignments'
        ordering = ['-assigned_at']
        constraints = [
            models.UniqueConstraint(
                fields=['staff', 'subject', 'academic_class', 'academic_year'],
                name='unique_subject_handler_assignment',
            )
        ]
        indexes = [
            models.Index(fields=['staff', 'is_active']),
            models.Index(fields=['subject', 'academic_class', 'is_active']),
        ]

    def save(self, *args, **kwargs):
        if self.academic_class and not self.academic_year:
            self.academic_year = self.academic_class.academic_year
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.staff.full_name} handles {self.subject.subject_code} for {self.academic_class.label}'
