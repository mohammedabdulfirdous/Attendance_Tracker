"""
Safe initial administrator setup command.

Reads credentials from environment variables (INITIAL_ADMIN_USERNAME,
INITIAL_ADMIN_EMAIL, INITIAL_ADMIN_PASSWORD) or command-line flags,
creating an ADMIN user only if one does not already exist.
"""

import os
from django.core.management.base import BaseCommand, CommandError
from accounts.models import User
from academics.models import CollegeSettings, log_audit


class Command(BaseCommand):
    help = 'Safely create the initial administrator account and default college settings.'

    def add_arguments(self, parser):
        parser.add_argument('--username', type=str, help='Admin username')
        parser.add_argument('--email', type=str, help='Admin email address')
        parser.add_argument('--password', type=str, help='Admin password (min 8 chars)')

    def handle(self, *args, **options):
        username = options.get('username') or os.environ.get('INITIAL_ADMIN_USERNAME') or 'admin'
        email = options.get('email') or os.environ.get('INITIAL_ADMIN_EMAIL') or 'admin@college.edu'
        password = options.get('password') or os.environ.get('INITIAL_ADMIN_PASSWORD')

        if not password:
            raise CommandError(
                'Provide INITIAL_ADMIN_PASSWORD in .env or pass --password <strong_password>.'
            )
        if len(password) < 8:
            raise CommandError('Admin password must be at least 8 characters long.')

        settings_obj = CollegeSettings.get_settings()
        self.stdout.write(
            self.style.SUCCESS(
                f'College settings ready (Academic Year: {settings_obj.academic_year}, '
                f'Min Attendance: {settings_obj.minimum_attendance_percentage}%).'
            )
        )

        if User.objects.filter(username=username).exists():
            self.stdout.write(
                self.style.WARNING(f'Admin user "{username}" already exists. Skipping creation.')
            )
            return

        admin_user = User.objects.create_superuser(
            username=username,
            email=email,
            password=password,
            first_name='College',
            last_name='Administrator',
            role=User.Role.ADMIN,
        )
        log_audit(
            user=admin_user,
            action='INITIAL_ADMIN_SETUP',
            affected_model='User',
            affected_record_id=admin_user.pk,
            description=f'Initial administrator account "{username}" created via setup command.',
        )
        self.stdout.write(
            self.style.SUCCESS(f'Successfully created initial administrator "{username}" ({email}).')
        )
