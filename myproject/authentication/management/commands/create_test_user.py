"""
Management command to create a test user.

Usage:
    python manage.py create_test_user
"""
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from auth.models import Role
from clients.models import Client

User = get_user_model()


class Command(BaseCommand):
    help = 'Create a test user for JWT authentication'

    def add_arguments(self, parser):
        parser.add_argument('--username', type=str, default='admin', help='Username')
        parser.add_argument('--email', type=str, default='admin@example.com', help='Email')
        parser.add_argument('--password', type=str, default='password123', help='Password')
        parser.add_argument('--tenant', type=str, help='Tenant schema name')
        parser.add_argument('--role', type=str, default='admin', choices=['admin', 'manager', 'user'], help='Role')

    def handle(self, *args, **options):
        username = options['username']
        email = options['email']
        password = options['password']
        role_name = options['role']
        
        # Get tenant
        if options['tenant']:
            try:
                tenant = Client.objects.get(schema_name=options['tenant'])
            except Client.DoesNotExist:
                self.stdout.write(self.style.ERROR(f'Tenant not found: {options["tenant"]}'))
                return
        else:
            # Get first tenant
            tenant = Client.objects.exclude(schema_name='public').first()
            if not tenant:
                self.stdout.write(self.style.ERROR('No tenants found. Create a tenant first.'))
                return
        
        # Get role
        try:
            role = Role.objects.get(name=role_name)
        except Role.DoesNotExist:
            self.stdout.write(self.style.ERROR(f'Role not found: {role_name}. Run setup_jwt first.'))
            return
        
        # Check if user exists
        if User.objects.filter(username=username, tenant=tenant).exists():
            self.stdout.write(self.style.WARNING(f'User already exists: {username} in {tenant.schema_name}'))
            return
        
        # Create user
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            tenant=tenant,
            role=role,
            is_tenant_admin=(role_name == 'admin'),
            first_name='Test',
            last_name='User'
        )
        
        self.stdout.write(self.style.SUCCESS(f'\n✓ Created user: {username}'))
        self.stdout.write(f'  Email: {email}')
        self.stdout.write(f'  Tenant: {tenant.name} ({tenant.schema_name})')
        self.stdout.write(f'  Role: {role.get_name_display()}')
        self.stdout.write(f'\nTest login with:')
        self.stdout.write(self.style.WARNING(f'''
curl -X POST http://localhost:8000/api/auth/login/ \\
  -H "Content-Type: application/json" \\
  -d '{{"username":"{username}","password":"{password}","tenant_schema":"{tenant.schema_name}"}}'
        '''))
