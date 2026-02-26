from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import TenantUser, Role


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ['name', 'description', 'created_at']
    search_fields = ['name', 'description']
    list_filter = ['created_at']


@admin.register(TenantUser)
class TenantUserAdmin(BaseUserAdmin):
    list_display = [
        'username', 'email', 'first_name', 'last_name',
        'tenant', 'display_roles', 'is_approved', 'is_tenant_admin', 'is_active'
    ]
    list_filter = ['is_active', 'is_staff', 'is_superuser', 'roles', 'tenant', 'is_tenant_admin', 'is_approved']
    search_fields = ['username', 'email', 'first_name', 'last_name']
    
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'email', 'phone')}),
        ('Tenant & Roles', {'fields': ('tenant', 'roles', 'is_approved', 'is_tenant_admin', 'administered_tenants')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'date_joined', 'created_at', 'updated_at')}),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'password1', 'password2', 'tenant', 'roles'),
        }),
    )
    
    readonly_fields = ['created_at', 'updated_at', 'last_login', 'date_joined']

    def display_roles(self, obj):
        return ", ".join([r.get_name_display() for r in obj.roles.all()]) or "-"
    display_roles.short_description = 'Roles'
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        # Superusers see all users
        if request.user.is_superuser:
            return qs
        # Tenant admins see only users from their tenant
        return qs.filter(tenant=request.user.tenant)
