"""
Management command to initialize JWT authentication system.
Run this after migrations to set up roles and create initial users.

Usage:
    python manage.py setup_jwt
"""
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from auth.models import Role
from clients.models import Client

User = get_user_model()


class Command(BaseCommand):
    help = 'Initialize JWT authentication system with roles and test users'

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.SUCCESS('\n=== JWT Authentication Setup ===\n'))
        
        # Create roles
        self.stdout.write('Creating roles...')
        
        admin_role, created = Role.objects.get_or_create(
            name=Role.ADMIN,
            defaults={'description': 'Administrator with full access'}
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f'✓ Created role: {admin_role}'))
        else:
            self.stdout.write(f'  Role already exists: {admin_role}')
        
        manager_role, created = Role.objects.get_or_create(
            name=Role.MANAGER,
            defaults={'description': 'Manager with limited admin access'}
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f'✓ Created role: {manager_role}'))
        else:
            self.stdout.write(f'  Role already exists: {manager_role}')
        
        user_role, created = Role.objects.get_or_create(
            name=Role.USER,
            defaults={'description': 'Regular user'}
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f'✓ Created role: {user_role}'))
        else:
            self.stdout.write(f'  Role already exists: {user_role}')
        
        # Check for tenants
        self.stdout.write('\nChecking tenants...')
        tenants = Client.objects.exclude(schema_name='public').all()
        
        if not tenants.exists():
            self.stdout.write(self.style.WARNING('⚠ No tenants found. Create a tenant first.'))
            return
        
        for tenant in tenants:
            self.stdout.write(f'  Found tenant: {tenant.name} ({tenant.schema_name})')
        
        # Ask to create test user
        self.stdout.write('\n' + '='*50)
        self.stdout.write(self.style.SUCCESS('Setup completed!'))
        self.stdout.write('\nTo create a test user, run:')
        self.stdout.write(self.style.WARNING('python manage.py create_test_user'))
        self.stdout.write('\nOr create manually via Django shell:')
        self.stdout.write("""
from auth.models import TenantUser, Role
from clients.models import Client

tenant = Client.objects.get(schema_name='YOUR_TENANT')
admin_role = Role.objects.get(name='admin')

user = TenantUser.objects.create_user(
    username='admin',
    email='admin@example.com',
    password='password123',
    tenant=tenant,
    role=admin_role,
    is_tenant_admin=True
)
        """)
