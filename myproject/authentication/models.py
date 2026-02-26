from django.db import models
from django.contrib.auth.models import AbstractUser
from clients.models import Client


class Role(models.Model):
    """User roles for permission management"""
    ADMIN = 'admin'
    REGISTERED_USER = 'registered_user'
    REGISTERED_BUYER = 'registered_buyer'
    TENANT_ADMIN = 'tenant_admin'
    REGISTERED_TENANT_USER = 'registered_tenant_user'

    ROLE_CHOICES = [
        (ADMIN, 'Admin'),
        (REGISTERED_USER, 'Registered User'),
        (REGISTERED_BUYER, 'Registered Buyer'),
        (TENANT_ADMIN, 'Tenant Admin'),
        (REGISTERED_TENANT_USER, 'Registered Tenant User'),
    ]
    
    name = models.CharField(max_length=32, choices=ROLE_CHOICES, unique=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.get_name_display()


class TenantUser(AbstractUser):
    """
    Custom user model that is tenant-aware and role-aware.
    Each user belongs to a tenant and has a role.
    Uses email as the primary login field to support multi-tenancy.
    """
    # Use email as the unique identifier for login
    email = models.EmailField(
        unique=True,
        help_text="Email address used for login"
    )
    
    # Username can be duplicate across tenants
    username = models.CharField(
        max_length=150,
        help_text='Display name. 150 characters or fewer.',
    )
    
    # Link to tenant (multi-tenant support)
    tenant = models.ForeignKey(
        Client,
        on_delete=models.CASCADE,
        related_name='users',
        null=True,
        blank=True,
        help_text="The tenant this user belongs to (optional for superusers)"
    )
    
    # Roles: allow multiple roles per user (e.g., registered_buyer + tenant_admin)
    roles = models.ManyToManyField(
        Role,
        related_name='users',
        blank=True,
        help_text="The set of roles assigned to this user"
    )

    # Approval for becoming a registered_buyer in public schema
    is_approved = models.BooleanField(
        default=False,
        help_text="Admin-approved to become a registered_buyer"
    )

    # Tenants this user administers (as tenant_admin)
    administered_tenants = models.ManyToManyField(
        Client,
        related_name='administrators',
        blank=True,
        help_text="Tenants where the user is tenant_admin"
    )
    
    # Additional user metadata
    phone = models.CharField(max_length=20, blank=True)
    is_tenant_admin = models.BooleanField(
        default=False,
        help_text="Can manage tenant settings"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # Use email for authentication
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']  # Required for createsuperuser
    
    class Meta:
        db_table = 'authentication_tenant_user'
        verbose_name = 'Tenant User'
        verbose_name_plural = 'Tenant Users'
    
    def __str__(self):
        if self.tenant:
            return f"{self.username} ({self.tenant.name})"
        return f"{self.username} (No Tenant)"
    
    @property
    def is_admin(self):
        """Check if user has admin role"""
        return self.roles.filter(name=Role.ADMIN).exists()
    
    @property
    def is_manager(self):
        """Compatibility stub (not used in new design)"""
        return False

    def has_role(self, role_name: str) -> bool:
        return self.roles.filter(name=role_name).exists()

    def grant_role(self, role_name: str):
        role, _ = Role.objects.get_or_create(name=role_name)
        self.roles.add(role)

    def revoke_role(self, role_name: str):
        try:
            role = Role.objects.get(name=role_name)
            self.roles.remove(role)
        except Role.DoesNotExist:
            pass
