from django import forms
from django.contrib.auth import authenticate
from accounts.models import User


class RoleLoginForm(forms.Form):
    """
    Login form supporting username or registered email, password, and role validation.
    """

    ROLE_CHOICES = [
        (User.Role.STUDENT, 'Student Login'),
        (User.Role.STAFF, 'Staff Login'),
        (User.Role.ADMIN, 'Admin Login'),
    ]

    role = forms.ChoiceField(
        choices=ROLE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_role'}),
        label='Login Portal',
    )
    identifier = forms.CharField(
        max_length=150,
        label='Username or Registered Email',
        widget=forms.TextInput(
            attrs={
                'class': 'form-input',
                'placeholder': 'Enter username or registered email',
                'autocomplete': 'username',
                'autofocus': True,
            }
        ),
    )
    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': 'form-input',
                'placeholder': 'Enter your password',
                'autocomplete': 'current-password',
                'id': 'id_password',
            }
        ),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        identifier = (cleaned_data.get('identifier') or '').strip()
        password = cleaned_data.get('password')
        selected_role = cleaned_data.get('role')

        if identifier and password:
            user = authenticate(self.request, username=identifier, password=password)
            if user is None:
                raise forms.ValidationError(
                    'Invalid username/email or password. Please verify your credentials and try again.'
                )
            if not user.is_active:
                raise forms.ValidationError(
                    'This account is deactivated. Please contact the college administrator.'
                )

            # Enforce strict role matching on the selected login portal
            effective_role = User.Role.ADMIN if user.is_admin_role else user.role
            if selected_role and effective_role != selected_role:
                role_labels = dict(self.ROLE_CHOICES)
                raise forms.ValidationError(
                    f'This account does not belong to {role_labels.get(selected_role, selected_role)}. '
                    f'Please select the correct login portal.'
                )
            self.user_cache = user

        return cleaned_data

    def get_user(self):
        return self.user_cache
