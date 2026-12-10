"""Role-based access control decorators and authorization helpers."""

from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def get_dashboard_url_name(user):
    """Return the URL name for the authenticated user's role dashboard."""
    if not user.is_authenticated:
        return 'accounts:login'
    if user.is_admin_role:
        return 'academics:admin_dashboard'
    if user.is_staff_role:
        return 'staff:dashboard'
    if user.is_student_role:
        return 'students:dashboard'
    return 'accounts:login'


def role_required(*allowed_roles, raise_403=False):
    """
    Restrict a view to users having one of the specified roles.
    Always validates on the server side (never relies only on hiding UI buttons).
    """
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            has_access = (
                user.role in allowed_roles
                or (user.is_superuser and 'ADMIN' in allowed_roles)
            )
            if not has_access:
                if raise_403:
                    raise PermissionDenied('You are not authorized to access this page.')
                messages.error(
                    request,
                    'Access denied: You do not have permission to view that portal.',
                )
                return redirect(get_dashboard_url_name(user))
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def admin_required(view_func):
    return role_required('ADMIN')(view_func)


def staff_required(view_func):
    return role_required('STAFF')(view_func)


def student_required(view_func):
    return role_required('STUDENT')(view_func)
