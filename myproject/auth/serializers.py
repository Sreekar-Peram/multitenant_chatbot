from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import get_user_model
from clients.models import Client

User = get_user_model()


class TenantAwareTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Custom JWT serializer that adds:
    - User information (user_id, username, email)
    - Role information (role, is_admin, is_manager, is_tenant_admin)
    - Tenant information (tenant_id, tenant_name, schema_name)
    """
    
    # Add tenant field to login request
    tenant_schema = serializers.CharField(required=True, write_only=True)
    
    def validate(self, attrs):
        """Override to add tenant validation"""
        tenant_schema = attrs.pop('tenant_schema')
        
        # Validate tenant exists
        try:
            tenant = Client.objects.get(schema_name=tenant_schema)
        except Client.DoesNotExist:
            raise serializers.ValidationError({
                'tenant_schema': 'Invalid tenant'
            })
        
        # Get credentials
        username = attrs.get('username')
        password = attrs.get('password')
        
        # Find user in this tenant
        try:
            user = User.objects.get(username=username, tenant=tenant)
        except User.DoesNotExist:
            raise serializers.ValidationError({
                'detail': 'Invalid credentials or tenant'
            })
        
        # Check password
        if not user.check_password(password):
            raise serializers.ValidationError({
                'detail': 'Invalid credentials'
            })
        
        # Check if user is active
        if not user.is_active:
            raise serializers.ValidationError({
                'detail': 'User account is disabled'
            })
        
        # Set user for token generation
        attrs['user'] = user
        
        # Get tokens using parent class
        data = super().validate(attrs)
        
        # Add extra response data
        data['user'] = {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'role': user.role.name,
            'is_admin': user.is_admin,
            'is_manager': user.is_manager,
            'is_tenant_admin': user.is_tenant_admin,
        }
        
        data['tenant'] = {
            'id': tenant.id,
            'name': tenant.name,
            'schema_name': tenant.schema_name,
        }
        
        return data
    
    @classmethod
    def get_token(cls, user):
        """Add custom claims to JWT token"""
        token = super().get_token(user)
        
        # User claims
        token['user_id'] = user.id
        token['username'] = user.username
        token['email'] = user.email
        token['first_name'] = user.first_name
        token['last_name'] = user.last_name
        
        # Role claims (for authorization)
        token['role'] = user.role.name
        token['is_admin'] = user.is_admin
        token['is_manager'] = user.is_manager
        token['is_tenant_admin'] = user.is_tenant_admin
        
        # Tenant claims (for multi-tenancy)
        token['tenant_id'] = user.tenant.id
        token['tenant_name'] = user.tenant.name
        token['schema_name'] = user.tenant.schema_name
        
        return token


class UserSerializer(serializers.ModelSerializer):
    """Serializer for user details"""
    role_name = serializers.CharField(source='role.get_name_display', read_only=True)
    tenant_name = serializers.CharField(source='tenant.name', read_only=True)
    
    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name',
            'role', 'role_name', 'tenant', 'tenant_name',
            'is_tenant_admin', 'is_active', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class RegisterSerializer(serializers.ModelSerializer):
    """Serializer for user registration"""
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)
    tenant_schema = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = [
            'username', 'email', 'password', 'password_confirm',
            'first_name', 'last_name', 'tenant_schema', 'role'
        ]
    
    def validate(self, attrs):
        """Validate registration data"""
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({
                'password': 'Passwords do not match'
            })
        
        # Validate tenant
        tenant_schema = attrs.get('tenant_schema')
        try:
            tenant = Client.objects.get(schema_name=tenant_schema)
            attrs['tenant'] = tenant
        except Client.DoesNotExist:
            raise serializers.ValidationError({
                'tenant_schema': 'Invalid tenant'
            })
        
        return attrs
    
    def create(self, validated_data):
        """Create new user"""
        validated_data.pop('password_confirm')
        validated_data.pop('tenant_schema')
        
        password = validated_data.pop('password')
        user = User.objects.create(**validated_data)
        user.set_password(password)
        user.save()
        
        return user