from rest_framework import status, generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import get_user_model

from .serializers import (
    TenantAwareTokenObtainPairSerializer,
    UserSerializer,
    RegisterSerializer,
    CustomRefreshToken
)
from .models import Role
from .permissions import IsAdmin
from clients.models import Client

User = get_user_model()


class TenantAwareTokenObtainPairView(TokenObtainPairView):
    """
    Custom login view with tenant awareness.
    
    Request:
    {
        "username": "john",
        "password": "password123",
        "tenant_schema": "tenant_abc"
    }
    
    Response:
    {
        "access": "eyJ0eXAiOiJ...",
        "refresh": "eyJ0eXAiOiJ...",
        "user": {
            "id": 1,
            "username": "john",
            "email": "john@example.com",
            "role": "admin",
            "is_admin": true,
            "is_manager": false,
            "is_tenant_admin": true
        },
        "tenant": {
            "id": 1,
            "name": "Acme Corp",
            "schema_name": "tenant_abc"
        }
    }
    """
    serializer_class = TenantAwareTokenObtainPairSerializer
    permission_classes = [AllowAny]


@api_view(['POST'])
@permission_classes([AllowAny])
def register_user(request):
    """
    Register a new user in public schema.
    User gets 'registered_user' role and is_approved=False.
    Admin must approve to become registered_buyer.
    
    Request:
    {
        "username": "newuser",
        "email": "user@example.com",
        "password": "password123",
        "password_confirm": "password123",
        "first_name": "John",
        "last_name": "Doe"
    }
    """
    serializer = RegisterSerializer(data=request.data)
    
    if serializer.is_valid():
        user = serializer.save()
        
        # Generate tokens for immediate login
        refresh = CustomRefreshToken.for_user(user)
        
        return Response({
            'message': 'User registered successfully. Awaiting admin approval.',
            'user': UserSerializer(user).data,
            'tokens': {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
            }
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated, IsAdmin])
def approve_user(request, user_id):
    """
    Admin approves a registered_user to become registered_buyer.
    Only admin can approve users.
    
    Request: POST /api/auth/users/<user_id>/approve/
    """
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response(
            {'error': 'User not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    if user.is_approved:
        return Response(
            {'error': 'User already approved'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    # Approve user and grant registered_buyer role
    user.is_approved = True
    user.save()
    user.grant_role(Role.REGISTERED_BUYER)
    
    return Response({
        'message': f'User {user.username} approved as registered_buyer',
        'user': UserSerializer(user).data
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_current_user(request):
    """
    Get current authenticated user details.
    
    Headers:
    Authorization: Bearer <access_token>
    
    Response includes user, roles, and tenant information.
    """
    serializer = UserSerializer(request.user)
    
    # Add JWT claims info
    roles_list = list(request.user.roles.values_list('name', flat=True))
    return Response({
        'user': serializer.data,
        'jwt_claims': {
            'user_id': request.user.id,
            'username': request.user.username,
            'roles': roles_list,
            'is_admin': request.user.is_admin,
            'is_approved': request.user.is_approved,
            'tenant_id': request.user.tenant.id if request.user.tenant else None,
            'tenant_name': request.user.tenant.name if request.user.tenant else None,
            'schema_name': request.user.tenant.schema_name if request.user.tenant else 'public',
        }
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def logout_user(request):
    """
    Logout user by blacklisting the refresh token.
    
    Request:
    {
        "refresh": "eyJ0eXAiOiJ..."
    }
    """
    try:
        refresh_token = request.data.get('refresh')
        if not refresh_token:
            return Response(
                {'error': 'Refresh token is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        token = RefreshToken(refresh_token)
        token.blacklist()
        
        return Response({
            'message': 'Successfully logged out'
        }, status=status.HTTP_205_RESET_CONTENT)
    
    except Exception as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_400_BAD_REQUEST
        )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def check_permissions(request):
    """
    Check user permissions based on roles.
    
    Returns what actions the user can perform.
    """
    user = request.user
    roles = list(user.roles.values_list('name', flat=True))
    
    is_tenant_admin = user.has_role(Role.TENANT_ADMIN)
    is_registered_buyer = user.has_role(Role.REGISTERED_BUYER)
    
    permissions = {
        'can_create_tenant': user.is_approved and is_registered_buyer,
        'can_manage_tenant_users': is_tenant_admin or user.is_admin,
        'can_approve_users': user.is_admin,
        'can_upload_documents': Role.REGISTERED_TENANT_USER in roles or is_tenant_admin,
        'can_chat': Role.REGISTERED_TENANT_USER in roles or is_tenant_admin,
        'can_view_all_tenants': user.is_admin,
    }
    
    return Response({
        'user': user.username,
        'roles': roles,
        'permissions': permissions
    })
