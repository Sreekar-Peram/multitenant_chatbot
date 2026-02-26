from django.db import models
from django.conf import settings
from django_tenants.models import TenantMixin, DomainMixin
import secrets

class Client(TenantMixin):
    name = models.CharField(max_length=100)
    created_on = models.DateField(auto_now_add=True)
    # Key used by tenant_admin to onboard registered_tenant_user accounts
    registration_key = models.CharField(max_length=64, blank=True)
    # Owner of this tenant (registered_buyer/admin)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="owned_clients",
        null=True,
        blank=True,
    )

    # default true, schema will be automatically created and synced when it is saved
    auto_create_schema = True

    def regenerate_registration_key(self):
        self.registration_key = secrets.token_urlsafe(48)[:64]
        self.save(update_fields=["registration_key"])

class Domain(DomainMixin):
    pass