from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.contrib.auth import get_user_model

from .serializers import (
    ClientSerializer,
    CreateTenantSerializer,
    TenantUserRegisterSerializer
)
from .models import Client
from authentication.models import Role
from authentication.serializers import UserSerializer, CustomRefreshToken

User = get_user_model()


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_tenant(request):
    """
    Create a new tenant. Only approved users (registered_buyer) can create tenants.
    Creator becomes tenant_admin for the new tenant.
    
    Request:
    {
        "name": "Acme Corporation",
        "schema_name": "acme_corp",
        "domain": "acme.localhost"
    }
    
    Response:
    {
        "message": "Tenant created successfully",
        "tenant": {
            "id": 1,
            "name": "Acme Corporation",
            "schema_name": "acme_corp",
            "registration_key": "xyz123..."
        }
    }
    """
    # Check if user is approved registered_buyer
    if not request.user.is_approved or not request.user.has_role(Role.REGISTERED_BUYER):
        return Response(
            {'error': 'Only approved registered buyers can create tenants'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    serializer = CreateTenantSerializer(
        data=request.data,
        context={'request': request}
    )
    
    if serializer.is_valid():
        tenant = serializer.save()
        
        return Response({
            'message': 'Tenant created successfully',
            'tenant': {
                'id': tenant.id,
                'name': tenant.name,
                'schema_name': tenant.schema_name,
                'registration_key': tenant.registration_key
            }
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([AllowAny])
def register_tenant_user(request):
    """
    Register a new user in a tenant using registration key.
    User gets 'registered_tenant_user' role.
    
    Request:
    {
        "username": "tenantuser",
        "email": "user@tenant.com",
        "password": "password123",
        "password_confirm": "password123",
        "first_name": "Jane",
        "last_name": "Doe",
        "tenant_schema": "acme_corp",
        "registration_key": "xyz123..."
    }
    
    Response:
    {
        "message": "Tenant user registered successfully",
        "user": {...},
        "tokens": {
            "access": "...",
            "refresh": "..."
        }
    }
    """
    serializer = TenantUserRegisterSerializer(data=request.data)
    
    if serializer.is_valid():
        user = serializer.save()
        
        # Generate tokens for immediate login
        refresh = CustomRefreshToken.for_user(user)
        
        return Response({
            'message': 'Tenant user registered successfully',
            'user': UserSerializer(user).data,
            'tokens': {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
            }
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def list_my_tenants(request):
    """
    List all tenants where the current user is a tenant_admin.
    
    Response:
    {
        "tenants": [
            {
                "id": 1,
                "name": "Acme Corp",
                "schema_name": "acme_corp",
                "created_on": "2025-01-01",
                "registration_key": "xyz123..."
            }
        ]
    }
    """
    tenants = request.user.administered_tenants.all()
    serializer = ClientSerializer(tenants, many=True)
    
    return Response({
        'tenants': serializer.data
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_tenant_details(request, schema_name):
    """
    Get details of a specific tenant.
    Only tenant_admins of that tenant or global admins can view.
    
    Response:
    {
        "tenant": {
            "id": 1,
            "name": "Acme Corp",
            "schema_name": "acme_corp",
            "created_on": "2025-01-01",
            "registration_key": "xyz123..."
        }
    }
    """
    try:
        tenant = Client.objects.get(schema_name=schema_name)
    except Client.DoesNotExist:
        return Response(
            {'error': 'Tenant not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    # Check permissions: must be admin or tenant_admin of this tenant
    if not request.user.is_admin and tenant not in request.user.administered_tenants.all():
        return Response(
            {'error': 'Permission denied'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    serializer = ClientSerializer(tenant)
    return Response({
        'tenant': serializer.data
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def regenerate_registration_key(request, schema_name):
    """
    Regenerate registration key for a tenant.
    Only tenant_admins of that tenant can regenerate.
    
    Response:
    {
        "message": "Registration key regenerated successfully",
        "registration_key": "new_xyz123..."
    }
    """
    try:
        tenant = Client.objects.get(schema_name=schema_name)
    except Client.DoesNotExist:
        return Response(
            {'error': 'Tenant not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    # Check permissions: must be tenant_admin of this tenant
    if tenant not in request.user.administered_tenants.all():
        return Response(
            {'error': 'Only tenant administrators can regenerate registration keys'},
            status=status.HTTP_403_FORBIDDEN
        )
    
    tenant.regenerate_registration_key()
    
    return Response({
        'message': 'Registration key regenerated successfully',
        'registration_key': tenant.registration_key
    })
