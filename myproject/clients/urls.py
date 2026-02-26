from django.urls import path

from .views import (
    create_tenant,
    register_tenant_user,
    list_my_tenants,
    get_tenant_details,
    regenerate_registration_key,
)

app_name = 'clients'

urlpatterns = [
    # Tenant creation
    path('create/', create_tenant, name='create_tenant'),
    
    # Tenant user registration
    path('register/', register_tenant_user, name='register_tenant_user'),
    
    # Tenant management
    path('my-tenants/', list_my_tenants, name='list_my_tenants'),
    path('<str:schema_name>/', get_tenant_details, name='get_tenant_details'),
    path('<str:schema_name>/regenerate-key/', regenerate_registration_key, name='regenerate_key'),
]
