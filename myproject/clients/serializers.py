from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Client, Domain

User = get_user_model()


class ClientSerializer(serializers.ModelSerializer):
    """Serializer for tenant/client details"""
    
    class Meta:
        model = Client
        fields = ['id', 'name', 'schema_name', 'created_on', 'registration_key']
        read_only_fields = ['id', 'created_on', 'registration_key']


class CreateTenantSerializer(serializers.Serializer):
    """Serializer for creating a new tenant (registered_buyer only)"""
    name = serializers.CharField(max_length=100)
    schema_name = serializers.CharField(max_length=63)
    domain = serializers.CharField(max_length=253)
    
    def validate_schema_name(self, value):
        """Ensure schema name is unique and valid"""
        if Client.objects.filter(schema_name=value).exists():
            raise serializers.ValidationError("Schema name already exists")
        
        # Schema name validation
        if not value.islower() or not value.replace('_', '').isalnum():
            raise serializers.ValidationError(
                "Schema name must be lowercase and contain only letters, numbers, and underscores"
            )
        
        return value
    
    def validate_domain(self, value):
        """Ensure domain is unique"""
        if Domain.objects.filter(domain=value).exists():
            raise serializers.ValidationError("Domain already exists")
        return value
    
    def create(self, validated_data):
        """Create tenant and assign creator as tenant_admin"""
        from authentication.models import Role
        
        user = self.context['request'].user
        
        # Create tenant
        tenant = Client.objects.create(
            name=validated_data['name'],
            schema_name=validated_data['schema_name']
        )
        
        # Generate registration key for the tenant
        tenant.regenerate_registration_key()
        
        # Create domain
        Domain.objects.create(
            domain=validated_data['domain'],
            tenant=tenant,
            is_primary=True
        )
        
        # Add user as tenant admin
        user.administered_tenants.add(tenant)
        user.grant_role(Role.TENANT_ADMIN)
        
        return tenant


class TenantUserRegisterSerializer(serializers.ModelSerializer):
    """Serializer for tenant user registration with registration key"""
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)
    registration_key = serializers.CharField(write_only=True)
    tenant_schema = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = [
            'username', 'email', 'password', 'password_confirm',
            'first_name', 'last_name', 'registration_key', 'tenant_schema'
        ]
    
    def validate(self, attrs):
        """Validate tenant registration data"""
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({
                'password': 'Passwords do not match'
            })
        
        # Validate tenant and registration key
        tenant_schema = attrs.get('tenant_schema')
        registration_key = attrs.get('registration_key')
        
        try:
            tenant = Client.objects.get(schema_name=tenant_schema)
        except Client.DoesNotExist:
            raise serializers.ValidationError({
                'tenant_schema': 'Invalid tenant'
            })
        
        if tenant.registration_key != registration_key:
            raise serializers.ValidationError({
                'registration_key': 'Invalid registration key'
            })
        
        attrs['tenant'] = tenant
        return attrs
    
    def create(self, validated_data):
        """Create new tenant user with registered_tenant_user role"""
        from authentication.models import Role
        
        validated_data.pop('password_confirm')
        validated_data.pop('registration_key')
        validated_data.pop('tenant_schema')
        password = validated_data.pop('password')
        
        user = User.objects.create(**validated_data)
        user.set_password(password)
        user.save()
        
        # Assign registered_tenant_user role
        user.grant_role(Role.REGISTERED_TENANT_USER)
        
        return user
