from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Custom User model supporting Student, Staff, and Admin roles.
    Uses Django's built-in password hashing and session authentication.
    """

    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Administrator'
        STAFF = 'STAFF', 'Staff'
        STUDENT = 'STUDENT', 'Student'

    email = models.EmailField('email address', unique=True, db_index=True)
    role = models.CharField(
        max_length=15,
        choices=Role.choices,
        default=Role.STUDENT,
        db_index=True,
    )

    class Meta:
        db_table = 'users'
        ordering = ['username']
        indexes = [
            models.Index(fields=['role', 'is_active']),
        ]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        if self.is_superuser:
            self.role = self.Role.ADMIN
            self.is_staff = True
        elif self.role == self.Role.ADMIN:
            self.is_staff = True
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_staff_role(self):
        return self.role == self.Role.STAFF

    @property
    def is_student_role(self):
        return self.role == self.Role.STUDENT

    @property
    def display_name(self):
        if self.is_student_role and hasattr(self, 'student_profile'):
            return self.student_profile.full_name
        if self.is_staff_role and hasattr(self, 'staff_profile'):
            return self.staff_profile.full_name
        full = self.get_full_name().strip()
        return full or self.username

    @property
    def initials(self):
        parts = self.display_name.split()
        if len(parts) >= 2:
            return (parts[0][0] + parts[-1][0]).upper()
        return self.display_name[:2].upper()

    def __str__(self):
        return f'{self.username} ({self.get_role_display()})'
