from django.db import models
from django.contrib.auth.models import AbstractUser
from clients.models import Client


class Role(models.Model):
    """User roles for permission management"""
    ADMIN = 'admin'
    MANAGER = 'manager'
    USER = 'user'
    
    ROLE_CHOICES = [
        (ADMIN, 'Admin'),
        (MANAGER, 'Manager'),
        (USER, 'User'),
    ]
    
    name = models.CharField(max_length=20, choices=ROLE_CHOICES, unique=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.get_name_display()


class TenantUser(AbstractUser):
    """
    Custom user model that is tenant-aware and role-aware.
    Each user belongs to a tenant and has a role.
    """
    # Link to tenant (multi-tenant support)
    tenant = models.ForeignKey(
        Client,
        on_delete=models.CASCADE,
        related_name='users',
        help_text="The tenant this user belongs to"
    )
    
    # Role for permission management
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name='users',
        help_text="User's role for authorization"
    )
    
    # Additional user metadata
    phone = models.CharField(max_length=20, blank=True)
    is_tenant_admin = models.BooleanField(
        default=False,
        help_text="Can manage tenant settings"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'auth_tenant_user'
        verbose_name = 'Tenant User'
        verbose_name_plural = 'Tenant Users'
        # Ensure username is unique per tenant
        unique_together = [['username', 'tenant']]
    
    def __str__(self):
        return f"{self.username} ({self.tenant.name})"
    
    @property
    def is_admin(self):
        """Check if user has admin role"""
        return self.role.name == Role.ADMIN
    
    @property
    def is_manager(self):
        """Check if user has manager role"""
        return self.role.name == Role.MANAGER
