from django.urls import path
from assessments import views

app_name = 'assessments'

urlpatterns = [
    path('marks/', views.marks_entry_view, name='marks_entry'),
    path(
        'preview/<int:subject_id>/<int:class_id>/',
        views.marks_preview_publish_view,
        name='preview_publish',
    ),
    path(
        'publish/<int:subject_id>/<int:class_id>/',
        views.publish_marks_action_view,
        name='publish_marks',
    ),
    path('history/<int:mark_id>/', views.mark_history_view, name='mark_history'),
]
