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
    RegisterSerializer
)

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
    Register a new user.
    
    Request:
    {
        "username": "newuser",
        "email": "user@example.com",
        "password": "password123",
        "password_confirm": "password123",
        "first_name": "John",
        "last_name": "Doe",
        "tenant_schema": "tenant_abc",
        "role": 1
    }
    """
    serializer = RegisterSerializer(data=request.data)
    
    if serializer.is_valid():
        user = serializer.save()
        
        # Generate tokens for immediate login
        refresh = RefreshToken.for_user(user)
        
        return Response({
            'message': 'User registered successfully',
            'user': UserSerializer(user).data,
            'tokens': {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
            }
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_current_user(request):
    """
    Get current authenticated user details.
    
    Headers:
    Authorization: Bearer <access_token>
    
    Response includes user, role, and tenant information.
    """
    serializer = UserSerializer(request.user)
    
    # Add JWT claims info
    return Response({
        'user': serializer.data,
        'jwt_claims': {
            'user_id': request.user.id,
            'username': request.user.username,
            'role': request.user.role.name,
            'is_admin': request.user.is_admin,
            'is_manager': request.user.is_manager,
            'tenant_id': request.user.tenant.id,
            'tenant_name': request.user.tenant.name,
            'schema_name': request.user.tenant.schema_name,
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
    Check user permissions based on role.
    
    Returns what actions the user can perform.
    """
    user = request.user
    
    permissions = {
        'can_upload_documents': True,  # All authenticated users
        'can_delete_documents': user.is_admin or user.is_manager,
        'can_manage_users': user.is_tenant_admin or user.is_admin,
        'can_manage_tenant': user.is_tenant_admin,
        'can_view_analytics': user.is_admin or user.is_manager,
    }
    
    return Response({
        'user': user.username,
        'role': user.role.name,
        'permissions': permissions
    })
