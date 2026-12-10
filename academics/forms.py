from django import forms
from django.db import transaction

from accounts.models import User
from academics.models import AcademicClass, CollegeSettings, Department, Subject
from assessments.models import Assessment
from staff.models import ClassInchargeAssignment, StaffProfile, SubjectHandlerAssignment
from students.models import StudentProfile, StudentSubjectEnrollment


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ['department_code', 'department_name']
        widgets = {
            'department_code': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., CSE'}),
            'department_name': forms.TextInput(
                attrs={'class': 'form-input', 'placeholder': 'e.g., Computer Science and Engineering'}
            ),
        }


class AcademicClassForm(forms.ModelForm):
    class Meta:
        model = AcademicClass
        fields = ['department', 'year_of_study', 'section', 'semester', 'academic_year', 'is_active']
        widgets = {
            'department': forms.Select(attrs={'class': 'form-select'}),
            'year_of_study': forms.Select(attrs={'class': 'form-select'}),
            'section': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., A'}),
            'semester': forms.Select(attrs={'class': 'form-select'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., 2025-2026'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = [
            'subject_code',
            'subject_name',
            'department',
            'year_of_study',
            'semester',
            'applicable_sections',
            'maximum_internal_marks',
            'calculation_method',
            'missing_mark_policy',
            'rounding_rule',
            'is_active',
        ]
        widgets = {
            'subject_code': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., CS301'}),
            'subject_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., Data Structures'}),
            'department': forms.Select(attrs={'class': 'form-select'}),
            'year_of_study': forms.Select(attrs={'class': 'form-select'}),
            'semester': forms.Select(attrs={'class': 'form-select'}),
            'applicable_sections': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'ALL or A,B'}),
            'maximum_internal_marks': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.5', 'min': '1'}),
            'calculation_method': forms.Select(attrs={'class': 'form-select'}),
            'missing_mark_policy': forms.Select(attrs={'class': 'form-select'}),
            'rounding_rule': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }


class AssessmentForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = [
            'assessment_name',
            'assessment_type',
            'maximum_marks',
            'weightage_percentage',
            'contributes_to_final',
            'publication_status',
            'display_order',
        ]
        widgets = {
            'assessment_name': forms.TextInput(
                attrs={'class': 'form-input', 'placeholder': 'e.g., Internal Test 1'}
            ),
            'assessment_type': forms.Select(attrs={'class': 'form-select'}),
            'maximum_marks': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.5', 'min': '1'}),
            'weightage_percentage': forms.NumberInput(
                attrs={'class': 'form-input', 'step': '0.5', 'min': '0', 'max': '100'}
            ),
            'contributes_to_final': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'publication_status': forms.Select(attrs={'class': 'form-select'}),
            'display_order': forms.NumberInput(attrs={'class': 'form-input', 'min': '1'}),
        }


class StudentCreateEditForm(forms.ModelForm):
    """Creates or updates both the Django User account and linked StudentProfile."""

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Login username'}),
    )
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(
            attrs={'class': 'form-input', 'placeholder': 'Min 8 chars (leave blank to keep current)'}
        ),
        help_text='Required for new students. Leave blank when editing to keep existing password.',
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        label='Active Account',
    )

    class Meta:
        model = StudentProfile
        fields = [
            'student_id',
            'full_name',
            'registered_email',
            'academic_class',
            'department',
            'year_of_study',
            'section',
            'semester',
            'academic_year',
        ]
        widgets = {
            'student_id': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., 23CSE001'}),
            'full_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Full student name'}),
            'registered_email': forms.EmailInput(
                attrs={'class': 'form-input', 'placeholder': 'student@college.edu'}
            ),
            'academic_class': forms.Select(attrs={'class': 'form-select'}),
            'department': forms.Select(attrs={'class': 'form-select'}),
            'year_of_study': forms.Select(attrs={'class': 'form-select'}),
            'section': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., A'}),
            'semester': forms.Select(attrs={'class': 'form-select'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., 2025-2026'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['academic_class'].queryset = AcademicClass.objects.select_related('department').filter(
            is_active=True
        )
        self.fields['academic_class'].required = False
        if self.instance and self.instance.pk:
            self.fields['username'].initial = self.instance.user.username
            self.fields['is_active'].initial = self.instance.user.is_active
        else:
            self.fields['password'].required = True
            settings_obj = CollegeSettings.get_settings()
            self.fields['academic_year'].initial = settings_obj.academic_year

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        qs = User.objects.filter(username__iexact=username)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise forms.ValidationError('A user with this username already exists.')
        return username

    def clean_registered_email(self):
        email = self.cleaned_data['registered_email'].strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise forms.ValidationError('This email address is already registered to another user.')
        return email

    def clean_password(self):
        pwd = self.cleaned_data.get('password') or ''
        if (not self.instance or not self.instance.pk) and len(pwd) < 8:
            raise forms.ValidationError('Password must be at least 8 characters long.')
        if pwd and len(pwd) < 8:
            raise forms.ValidationError('New password must be at least 8 characters long.')
        return pwd

    @transaction.atomic
    def save(self, commit=True):
        profile = super().save(commit=False)
        username = self.cleaned_data['username']
        email = self.cleaned_data['registered_email']
        password = self.cleaned_data.get('password')
        is_active = self.cleaned_data.get('is_active', True)

        if self.instance and self.instance.pk:
            user = self.instance.user
            user.username = username
            user.email = email
            user.is_active = is_active
            if password:
                user.set_password(password)
            user.save()
        else:
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                role=User.Role.STUDENT,
                is_active=is_active,
            )
            profile.user = user

        # Auto-link or resolve AcademicClass if not explicitly chosen
        if not profile.academic_class:
            matched_class = AcademicClass.objects.filter(
                department=profile.department,
                year_of_study=profile.year_of_study,
                section=profile.section.strip().upper(),
                semester=profile.semester,
                academic_year=profile.academic_year.strip(),
            ).first()
            if matched_class:
                profile.academic_class = matched_class

        if commit:
            profile.save()
        return profile


class StaffCreateEditForm(forms.ModelForm):
    """Creates or updates both the Django User account and linked StaffProfile."""

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Login username'}),
    )
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(
            attrs={'class': 'form-input', 'placeholder': 'Min 8 chars (leave blank to keep current)'}
        ),
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        label='Active Account',
    )

    class Meta:
        model = StaffProfile
        fields = [
            'staff_id',
            'full_name',
            'department',
            'designation',
            'registered_email',
            'can_edit_published_marks',
        ]
        widgets = {
            'staff_id': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., STF001'}),
            'full_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Full staff name'}),
            'department': forms.Select(attrs={'class': 'form-select'}),
            'designation': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., Assistant Professor'}),
            'registered_email': forms.EmailInput(
                attrs={'class': 'form-input', 'placeholder': 'staff@college.edu'}
            ),
            'can_edit_published_marks': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['username'].initial = self.instance.user.username
            self.fields['is_active'].initial = self.instance.user.is_active
        else:
            self.fields['password'].required = True

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        qs = User.objects.filter(username__iexact=username)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise forms.ValidationError('A user with this username already exists.')
        return username

    def clean_registered_email(self):
        email = self.cleaned_data['registered_email'].strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise forms.ValidationError('This email address is already registered to another user.')
        return email

    def clean_password(self):
        pwd = self.cleaned_data.get('password') or ''
        if (not self.instance or not self.instance.pk) and len(pwd) < 8:
            raise forms.ValidationError('Password must be at least 8 characters long.')
        if pwd and len(pwd) < 8:
            raise forms.ValidationError('New password must be at least 8 characters long.')
        return pwd

    @transaction.atomic
    def save(self, commit=True):
        profile = super().save(commit=False)
        username = self.cleaned_data['username']
        email = self.cleaned_data['registered_email']
        password = self.cleaned_data.get('password')
        is_active = self.cleaned_data.get('is_active', True)

        if self.instance and self.instance.pk:
            user = self.instance.user
            user.username = username
            user.email = email
            user.is_active = is_active
            if password:
                user.set_password(password)
            user.save()
        else:
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                role=User.Role.STAFF,
                is_active=is_active,
            )
            profile.user = user

        if commit:
            profile.save()
        return profile


class ClassInchargeAssignmentForm(forms.ModelForm):
    class Meta:
        model = ClassInchargeAssignment
        fields = ['staff', 'academic_class', 'academic_year', 'is_active']
        widgets = {
            'staff': forms.Select(attrs={'class': 'form-select'}),
            'academic_class': forms.Select(attrs={'class': 'form-select'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., 2025-2026'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['staff'].queryset = StaffProfile.objects.select_related('department', 'user').filter(
            user__is_active=True
        )
        self.fields['academic_class'].queryset = AcademicClass.objects.select_related('department').filter(
            is_active=True
        )
        if not self.instance.pk:
            self.fields['academic_year'].initial = CollegeSettings.get_settings().academic_year


class SubjectHandlerAssignmentForm(forms.ModelForm):
    class Meta:
        model = SubjectHandlerAssignment
        fields = ['staff', 'subject', 'academic_class', 'academic_year', 'is_active']
        widgets = {
            'staff': forms.Select(attrs={'class': 'form-select'}),
            'subject': forms.Select(attrs={'class': 'form-select'}),
            'academic_class': forms.Select(attrs={'class': 'form-select'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g., 2025-2026'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['staff'].queryset = StaffProfile.objects.select_related('department', 'user').filter(
            user__is_active=True
        )
        self.fields['subject'].queryset = Subject.objects.select_related('department').filter(is_active=True)
        self.fields['academic_class'].queryset = AcademicClass.objects.select_related('department').filter(
            is_active=True
        )
        if not self.instance.pk:
            self.fields['academic_year'].initial = CollegeSettings.get_settings().academic_year


class StudentEnrollmentForm(forms.ModelForm):
    class Meta:
        model = StudentSubjectEnrollment
        fields = ['subject', 'academic_class', 'academic_year', 'enrollment_status']
        widgets = {
            'subject': forms.Select(attrs={'class': 'form-select'}),
            'academic_class': forms.Select(attrs={'class': 'form-select'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-input'}),
            'enrollment_status': forms.Select(attrs={'class': 'form-select'}),
        }


class StudentCSVImportForm(forms.Form):
    csv_file = forms.FileField(
        label='Upload Student CSV File',
        widget=forms.ClearableFileInput(attrs={'class': 'form-input', 'accept': '.csv'}),
        help_text=(
            'Required columns: student_id, full_name, username, email, password, '
            'department_code, year_of_study, section, semester, academic_year'
        ),
    )


class CollegeSettingsForm(forms.ModelForm):
    class Meta:
        model = CollegeSettings
        fields = [
            'college_name',
            'academic_year',
            'minimum_attendance_percentage',
            'warning_attendance_percentage',
            'overall_attendance_method',
            'default_final_internal_maximum',
            'default_rounding_rule',
            'allow_multiple_class_incharges',
        ]
        widgets = {
            'college_name': forms.TextInput(attrs={'class': 'form-input'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-input'}),
            'minimum_attendance_percentage': forms.NumberInput(
                attrs={'class': 'form-input', 'step': '0.5', 'min': '0', 'max': '100'}
            ),
            'warning_attendance_percentage': forms.NumberInput(
                attrs={'class': 'form-input', 'step': '0.5', 'min': '0', 'max': '100'}
            ),
            'overall_attendance_method': forms.Select(attrs={'class': 'form-select'}),
            'default_final_internal_maximum': forms.NumberInput(
                attrs={'class': 'form-input', 'step': '0.5', 'min': '1'}
            ),
            'default_rounding_rule': forms.Select(attrs={'class': 'form-select'}),
            'allow_multiple_class_incharges': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }
