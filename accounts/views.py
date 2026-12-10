from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import get_dashboard_url_name
from accounts.forms import RoleLoginForm
from accounts.models import User
from academics.models import log_audit

ROLE_SLUG_MAP = {
    'student': User.Role.STUDENT,
    'staff': User.Role.STAFF,
    'admin': User.Role.ADMIN,
}


def landing_login_view(request):
    """
    Modern landing page with three clearly visible login role cards
    (Admin, Staff, Student) plus quick role login access.
    """
    if request.user.is_authenticated:
        return redirect(get_dashboard_url_name(request.user))
    return render(request, 'accounts/landing.html')


def role_login_view(request, role_slug='student'):
    """Role-specific login view validating credentials and matching user role."""
    if request.user.is_authenticated:
        return redirect(get_dashboard_url_name(request.user))

    selected_role = ROLE_SLUG_MAP.get(role_slug.lower())
    if not selected_role:
        return redirect('accounts:login')

    if request.method == 'POST':
        form = RoleLoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            log_audit(
                user=user,
                action='LOGIN',
                affected_model='User',
                affected_record_id=user.pk,
                description=f'{user.username} logged into {user.get_role_display()} portal.',
            )
            messages.success(request, f'Welcome back, {user.display_name}!')
            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url and next_url.startswith('/'):
                return redirect(next_url)
            return redirect(get_dashboard_url_name(user))
    else:
        form = RoleLoginForm(initial={'role': selected_role})

    role_meta = {
        User.Role.STUDENT: {
            'title': 'Student Portal Login',
            'subtitle': 'View your attendance percentage, weekly graphs, and published internal marks.',
            'badge': 'Student',
            'slug': 'student',
            'accent': 'student',
        },
        User.Role.STAFF: {
            'title': 'Staff Portal Login',
            'subtitle': 'Manage class attendance, record internal marks, and review student reports.',
            'badge': 'Staff',
            'slug': 'staff',
            'accent': 'staff',
        },
        User.Role.ADMIN: {
            'title': 'Administrator Login',
            'subtitle': 'Manage departments, classes, subjects, staff assignments, and college settings.',
            'badge': 'Admin',
            'slug': 'admin',
            'accent': 'admin',
        },
    }[selected_role]

    return render(
        request,
        'accounts/login.html',
        {
            'form': form,
            'selected_role': selected_role,
            'role_meta': role_meta,
            'next': request.GET.get('next', ''),
        },
    )


@login_required
def dashboard_redirect_view(request):
    """Redirect authenticated user to their role's dashboard."""
    return redirect(get_dashboard_url_name(request.user))


@login_required
@require_POST
def logout_view(request):
    """Secure POST-only logout with audit trail."""
    user = request.user
    log_audit(
        user=user,
        action='LOGOUT',
        affected_model='User',
        affected_record_id=user.pk,
        description=f'{user.username} logged out.',
    )
    logout(request)
    messages.info(request, 'You have been signed out safely.')
    return redirect('accounts:login')
