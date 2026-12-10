from django.urls import path
from accounts import views

app_name = 'accounts'

urlpatterns = [
    path('', views.landing_login_view, name='login'),
    path('login/', views.landing_login_view, name='login_portal'),
    path('login/<str:role_slug>/', views.role_login_view, name='role_login'),
    path('dashboard/', views.dashboard_redirect_view, name='dashboard_redirect'),
    path('logout/', views.logout_view, name='logout'),
]
