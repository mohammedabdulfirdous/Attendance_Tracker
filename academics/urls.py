from django.urls import path
from academics import views

app_name = 'academics'

urlpatterns = [
    path('dashboard/', views.admin_dashboard_view, name='admin_dashboard'),
    # Departments
    path('departments/', views.department_list_view, name='department_list'),
    path('departments/<int:pk>/delete/', views.department_delete_view, name='department_delete'),
    # Classes
    path('classes/', views.class_list_view, name='class_list'),
    path('classes/<int:pk>/auto-enroll/', views.class_auto_enroll_subjects_view, name='class_auto_enroll'),
    # Students
    path('students/', views.student_list_view, name='student_list'),
    path('students/add/', views.student_create_view, name='student_create'),
    path('students/<int:pk>/', views.student_detail_view, name='student_detail'),
    path('students/<int:pk>/edit/', views.student_edit_view, name='student_edit'),
    path('students/<int:pk>/toggle-active/', views.student_toggle_active_view, name='student_toggle_active'),
    path('students/import-csv/', views.student_import_csv_view, name='student_import_csv'),
    path('students/export-csv/', views.student_export_csv_view, name='student_export_csv'),
    # Staff
    path('staff/', views.staff_list_view, name='staff_list'),
    path('staff/add/', views.staff_create_view, name='staff_create'),
    path('staff/<int:pk>/edit/', views.staff_edit_view, name='staff_edit'),
    path('staff/<int:pk>/toggle-active/', views.staff_toggle_active_view, name='staff_toggle_active'),
    # Subjects & Assessments
    path('subjects/', views.subject_list_view, name='subject_list'),
    path('subjects/add/', views.subject_create_view, name='subject_create'),
    path('subjects/<int:pk>/edit/', views.subject_edit_view, name='subject_edit'),
    path('subjects/<int:pk>/assessments/', views.subject_assessments_view, name='subject_assessments'),
    path('assessments/<int:pk>/delete/', views.assessment_delete_view, name='assessment_delete'),
    # Assignments
    path('assign-class-incharge/', views.assign_class_incharge_view, name='assign_class_incharge'),
    path(
        'assign-class-incharge/<int:pk>/remove/',
        views.remove_class_incharge_view,
        name='remove_class_incharge',
    ),
    path('assign-subject-handler/', views.assign_subject_handler_view, name='assign_subject_handler'),
    path(
        'assign-subject-handler/<int:pk>/remove/',
        views.remove_subject_handler_view,
        name='remove_subject_handler',
    ),
    # Centralized Records, Audit Logs & Settings
    path('all-records/', views.all_records_view, name='all_records'),
    path('audit-logs/', views.audit_logs_view, name='audit_logs'),
    path('settings/', views.college_settings_view, name='settings'),
]
