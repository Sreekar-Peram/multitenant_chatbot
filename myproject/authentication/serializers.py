from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import get_user_model
from clients.models import Client

User = get_user_model()


class CustomRefreshToken(RefreshToken):
    """Custom RefreshToken that adds tenant and role claims"""
    
    @classmethod
    def for_user(cls, user):
        """Override to add custom claims"""
        token = super().for_user(user)
        
        # User claims
        token['user_id'] = user.id
        token['username'] = user.username
        token['email'] = user.email
        token['first_name'] = user.first_name
        token['last_name'] = user.last_name
        
        # Role claims (for authorization) - now multiple roles
        roles_list = list(user.roles.values_list('name', flat=True))
        token['roles'] = roles_list
        token['is_admin'] = user.is_admin
        token['is_approved'] = user.is_approved
        
        # Tenant claims (for multi-tenancy)
        if user.tenant:
            token['tenant_id'] = user.tenant.id
            token['tenant_name'] = user.tenant.name
            token['schema_name'] = user.tenant.schema_name
        else:
            token['tenant_id'] = None
            token['tenant_name'] = None
            token['schema_name'] = 'public'
        
        # Administered tenants
        administered = list(user.administered_tenants.values_list('schema_name', flat=True))
        token['administered_tenants'] = administered
        
        return token


class TenantAwareTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Custom JWT serializer that adds:
    - User information (user_id, username, email)
    - Role information (role, is_admin, is_manager, is_tenant_admin)
    - Tenant information (tenant_id, tenant_name, schema_name)
    
    Uses email for login instead of username to support multi-tenancy.
    """
    
    # Add tenant field and use email for login
    tenant_schema = serializers.CharField(required=True, write_only=True)
    email = serializers.EmailField(required=True, write_only=True)
    # Override username field from parent - not used for login
    username_field = 'email'
    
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
        
        # Get credentials - use email instead of username
        email = attrs.get(self.username_field)
        password = attrs.get('password')
        
        # Find user by email (globally unique)
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            raise serializers.ValidationError({
                'detail': 'Invalid credentials'
            })
        
        # Verify user belongs to the specified tenant
        if user.tenant.schema_name != tenant_schema:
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
        self.user = user
        
        # Generate tokens using custom token class
        refresh = CustomRefreshToken.for_user(user)
        
        data = {
            'refresh': str(refresh),
            'access': str(refresh.access_token),
        }
        
        # Add extra response data
        roles_list = list(user.roles.values_list('name', flat=True))
        data['user'] = {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'roles': roles_list,
            'is_admin': user.is_admin,
            'is_approved': user.is_approved,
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
        roles_list = list(user.roles.values_list('name', flat=True))
        token['roles'] = roles_list
        token['is_admin'] = user.is_admin
        token['is_approved'] = user.is_approved
        
        # Tenant claims (for multi-tenancy)
        if user.tenant:
            token['tenant_id'] = user.tenant.id
            token['tenant_name'] = user.tenant.name
            token['schema_name'] = user.tenant.schema_name
        else:
            token['tenant_id'] = None
            token['tenant_name'] = None
            token['schema_name'] = 'public'
        
        return token


class UserSerializer(serializers.ModelSerializer):
    """Serializer for user details"""
    roles_display = serializers.SerializerMethodField()
    tenant_name = serializers.CharField(source='tenant.name', read_only=True, allow_null=True)
    administered_tenants_list = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name',
            'roles', 'roles_display', 'tenant', 'tenant_name',
            'is_approved', 'is_active', 'created_at',
            'administered_tenants_list'
        ]
        read_only_fields = ['id', 'created_at']
    
    def get_roles_display(self, obj):
        return [role.get_name_display() for role in obj.roles.all()]
    
    def get_administered_tenants_list(self, obj):
        return [
            {'id': t.id, 'name': t.name, 'schema_name': t.schema_name}
            for t in obj.administered_tenants.all()
        ]


class RegisterSerializer(serializers.ModelSerializer):
    """Serializer for public schema user registration"""
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = [
            'username', 'email', 'password', 'password_confirm',
            'first_name', 'last_name'
        ]
    
    def validate(self, attrs):
        """Validate registration data"""
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({
                'password': 'Passwords do not match'
            })
        return attrs
    
    def create(self, validated_data):
        """Create new user in public schema with registered_user role"""
        from .models import Role
        
        validated_data.pop('password_confirm')
        password = validated_data.pop('password')
        
        # Get public tenant
        public_tenant = Client.objects.get(schema_name='public')
        
        user = User.objects.create(
            tenant=public_tenant,
            is_approved=False,
            **validated_data
        )
        user.set_password(password)
        user.save()
        
        # Assign registered_user role
        user.grant_role(Role.REGISTERED_USER)
        
        return user


