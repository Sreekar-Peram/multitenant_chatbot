from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    TenantAwareTokenObtainPairView,
    register_user,
    approve_user,
    get_current_user,
    logout_user,
    check_permissions,
)

app_name = 'authentication'

urlpatterns = [
    # JWT Authentication endpoints
    path('login/', TenantAwareTokenObtainPairView.as_view(), name='login'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('logout/', logout_user, name='logout'),
    
    # User registration (public schema only)
    path('register/', register_user, name='register'),
    
    # User management
    path('me/', get_current_user, name='current_user'),
    path('permissions/', check_permissions, name='permissions'),
    path('users/<int:user_id>/approve/', approve_user, name='approve_user'),  # Admin only
]
