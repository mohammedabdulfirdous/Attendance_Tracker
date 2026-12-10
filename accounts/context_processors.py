"""Global template context processor providing role navigation flags and college settings."""

from academics.models import CollegeSettings


def navigation_context(request):
    """Expose active college settings and staff assignment flags to all templates."""
    context = {
        'college_settings': None,
        'staff_is_class_incharge': False,
        'staff_is_subject_handler': False,
        'staff_profile_obj': None,
        'student_profile_obj': None,
    }
    try:
        context['college_settings'] = CollegeSettings.get_settings()
    except Exception:
        # Before initial migrations run, CollegeSettings table may not exist yet.
        context['college_settings'] = None

    user = getattr(request, 'user', None)
    if user and user.is_authenticated:
        if user.is_staff_role:
            try:
                staff_profile = user.staff_profile
                context['staff_profile_obj'] = staff_profile
                context['staff_is_class_incharge'] = staff_profile.class_incharge_assignments.filter(
                    is_active=True
                ).exists()
                context['staff_is_subject_handler'] = staff_profile.subject_handler_assignments.filter(
                    is_active=True
                ).exists()
            except Exception:
                pass
        elif user.is_student_role:
            try:
                context['student_profile_obj'] = user.student_profile
            except Exception:
                pass

    return context
