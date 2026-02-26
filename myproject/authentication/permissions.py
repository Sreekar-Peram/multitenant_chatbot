from rest_framework import permissions


class IsAdmin(permissions.BasePermission):
    """
    Permission check for admin role.
    """
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and request.user.is_admin


class IsRegisteredBuyer(permissions.BasePermission):
    """
    Permission check for registered_buyer role.
    """
    def has_permission(self, request, view):
        from .models import Role
        return (
            request.user 
            and request.user.is_authenticated 
            and request.user.is_approved
            and request.user.has_role(Role.REGISTERED_BUYER)
        )


class IsTenantAdmin(permissions.BasePermission):
    """
    Permission check for tenant_admin role.
    """
    def has_permission(self, request, view):
        from .models import Role
        return (
            request.user 
            and request.user.is_authenticated 
            and (request.user.is_admin or request.user.has_role(Role.TENANT_ADMIN))
        )


class IsRegisteredTenantUser(permissions.BasePermission):
    """
    Permission check for registered_tenant_user role.
    """
    def has_permission(self, request, view):
        from .models import Role
        return (
            request.user 
            and request.user.is_authenticated 
            and request.user.has_role(Role.REGISTERED_TENANT_USER)
        )


class IsOwnerOrAdmin(permissions.BasePermission):
    """
    Object-level permission to only allow owners or admins to edit objects.
    """
    def has_object_permission(self, request, view, obj):
        # Read permissions are allowed to any authenticated request
        if request.method in permissions.SAFE_METHODS:
            return True
        
        # Write permissions only to owner or admin
        if hasattr(obj, 'created_by'):
            return obj.created_by == request.user or request.user.is_admin
        
        return request.user.is_admin


class IsSameTenant(permissions.BasePermission):
    """
    Ensure user can only access resources from their own tenant.
    """
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated
    
    def has_object_permission(self, request, view, obj):
        # Check if object has a tenant field
        if hasattr(obj, 'tenant'):
            return obj.tenant == request.user.tenant
        
        # Check if object has a user field with a tenant
        if hasattr(obj, 'user'):
            return obj.user.tenant == request.user.tenant
        
        # Default to True if no tenant relationship
        return True
