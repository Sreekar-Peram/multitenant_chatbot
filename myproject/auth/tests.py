from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
import jwt
from django.conf import settings

from .models import Role, TenantUser
from clients.models import Client

User = get_user_model()


class RoleModelTest(TestCase):
    """Test Role model"""
    
    def test_create_role(self):
        """Test creating a role"""
        role = Role.objects.create(
            name=Role.ADMIN,
            description='Test admin role'
        )
        self.assertEqual(role.name, Role.ADMIN)
        self.assertEqual(str(role), 'Admin')
    
    def test_role_choices(self):
        """Test role choices are valid"""
        valid_roles = [Role.ADMIN, Role.MANAGER, Role.USER]
        for role_name in valid_roles:
            role = Role.objects.create(name=role_name)
            self.assertIn(role.name, [r[0] for r in Role.ROLE_CHOICES])


class TenantUserModelTest(TestCase):
    """Test TenantUser model"""
    
    def setUp(self):
        """Set up test data"""
        self.tenant = Client.objects.create(
            schema_name='test_tenant',
            name='Test Tenant'
        )
        self.role = Role.objects.create(
            name=Role.ADMIN,
            description='Admin role'
        )
    
    def test_create_user(self):
        """Test creating a user"""
        user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123',
            tenant=self.tenant,
            role=self.role
        )
        self.assertEqual(user.username, 'testuser')
        self.assertEqual(user.email, 'test@example.com')
        self.assertTrue(user.check_password('testpass123'))
        self.assertEqual(user.tenant, self.tenant)
        self.assertEqual(user.role, self.role)
    
    def test_user_is_admin_property(self):
        """Test is_admin property"""
        admin_role = Role.objects.create(name=Role.ADMIN)
        user_role = Role.objects.create(name=Role.USER)
        
        admin_user = User.objects.create_user(
            username='admin',
            password='pass123',
            tenant=self.tenant,
            role=admin_role
        )
        regular_user = User.objects.create_user(
            username='user',
            password='pass123',
            tenant=self.tenant,
            role=user_role
        )
        
        self.assertTrue(admin_user.is_admin)
        self.assertFalse(regular_user.is_admin)
    
    def test_user_is_manager_property(self):
        """Test is_manager property"""
        manager_role = Role.objects.create(name=Role.MANAGER)
        user = User.objects.create_user(
            username='manager',
            password='pass123',
            tenant=self.tenant,
            role=manager_role
        )
        self.assertTrue(user.is_manager)
    
    def test_user_string_representation(self):
        """Test user __str__ method"""
        user = User.objects.create_user(
            username='testuser',
            password='pass123',
            tenant=self.tenant,
            role=self.role
        )
        expected = f"testuser ({self.tenant.name})"
        self.assertEqual(str(user), expected)
    
    def test_unique_username_per_tenant(self):
        """Test username uniqueness per tenant"""
        tenant2 = Client.objects.create(
            schema_name='test_tenant2',
            name='Test Tenant 2'
        )
        
        # Same username in different tenants should work
        user1 = User.objects.create_user(
            username='john',
            password='pass123',
            tenant=self.tenant,
            role=self.role
        )
        user2 = User.objects.create_user(
            username='john',
            password='pass123',
            tenant=tenant2,
            role=self.role
        )
        
        self.assertEqual(user1.username, user2.username)
        self.assertNotEqual(user1.tenant, user2.tenant)


class JWTTokenTest(TestCase):
    """Test JWT token generation and claims"""
    
    def setUp(self):
        """Set up test data"""
        self.tenant = Client.objects.create(
            schema_name='test_tenant',
            name='Test Tenant'
        )
        self.role = Role.objects.create(
            name=Role.ADMIN,
            description='Admin role'
        )
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123',
            first_name='Test',
            last_name='User',
            tenant=self.tenant,
            role=self.role,
            is_tenant_admin=True
        )
    
    def test_token_generation(self):
        """Test JWT token can be generated"""
        refresh = RefreshToken.for_user(self.user)
        access = str(refresh.access_token)
        
        self.assertIsNotNone(access)
        self.assertTrue(len(access) > 0)
    
    def test_token_contains_user_claims(self):
        """Test token contains user claims"""
        refresh = RefreshToken.for_user(self.user)
        access_token = str(refresh.access_token)
        
        # Decode token
        decoded = jwt.decode(
            access_token,
            settings.SECRET_KEY,
            algorithms=['HS256']
        )
        
        # Check user claims
        self.assertEqual(decoded['user_id'], self.user.id)
        self.assertEqual(decoded['username'], 'testuser')
        self.assertEqual(decoded['email'], 'test@example.com')
        self.assertEqual(decoded['first_name'], 'Test')
        self.assertEqual(decoded['last_name'], 'User')
    
    def test_token_contains_role_claims(self):
        """Test token contains role claims"""
        refresh = RefreshToken.for_user(self.user)
        access_token = str(refresh.access_token)
        
        decoded = jwt.decode(
            access_token,
            settings.SECRET_KEY,
            algorithms=['HS256']
        )
        
        # Check role claims
        self.assertEqual(decoded['role'], Role.ADMIN)
        self.assertTrue(decoded['is_admin'])
        self.assertFalse(decoded['is_manager'])
        self.assertTrue(decoded['is_tenant_admin'])
    
    def test_token_contains_tenant_claims(self):
        """Test token contains tenant claims"""
        refresh = RefreshToken.for_user(self.user)
        access_token = str(refresh.access_token)
        
        decoded = jwt.decode(
            access_token,
            settings.SECRET_KEY,
            algorithms=['HS256']
        )
        
        # Check tenant claims
        self.assertEqual(decoded['tenant_id'], self.tenant.id)
        self.assertEqual(decoded['tenant_name'], 'Test Tenant')
        self.assertEqual(decoded['schema_name'], 'test_tenant')
    
    def test_token_expiration(self):
        """Test token has expiration time"""
        refresh = RefreshToken.for_user(self.user)
        access_token = str(refresh.access_token)
        
        decoded = jwt.decode(
            access_token,
            settings.SECRET_KEY,
            algorithms=['HS256']
        )
        
        # Check expiration exists
        self.assertIn('exp', decoded)
        self.assertIn('iat', decoded)
        
        # Verify it's 6 hours (21600 seconds)
        expiry_time = decoded['exp'] - decoded['iat']
        self.assertEqual(expiry_time, 21600)  # 6 hours = 21600 seconds


class AuthenticationAPITest(APITestCase):
    """Test authentication API endpoints"""
    
    def setUp(self):
        """Set up test data"""
        self.client = APIClient()
        self.tenant = Client.objects.create(
            schema_name='test_tenant',
            name='Test Tenant'
        )
        self.role = Role.objects.create(
            name=Role.ADMIN,
            description='Admin role'
        )
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123',
            tenant=self.tenant,
            role=self.role,
            is_tenant_admin=True
        )
        
        self.login_url = reverse('auth:login')
        self.refresh_url = reverse('auth:token_refresh')
        self.me_url = reverse('auth:current_user')
        self.logout_url = reverse('auth:logout')
        self.register_url = reverse('auth:register')
    
    def test_login_success(self):
        """Test successful login"""
        data = {
            'username': 'testuser',
            'password': 'testpass123',
            'tenant_schema': 'test_tenant'
        }
        response = self.client.post(self.login_url, data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertIn('user', response.data)
        self.assertIn('tenant', response.data)
        
        # Check user data
        self.assertEqual(response.data['user']['username'], 'testuser')
        self.assertEqual(response.data['user']['role'], Role.ADMIN)
        self.assertTrue(response.data['user']['is_admin'])
        
        # Check tenant data
        self.assertEqual(response.data['tenant']['schema_name'], 'test_tenant')
    
    def test_login_wrong_password(self):
        """Test login with wrong password"""
        data = {
            'username': 'testuser',
            'password': 'wrongpassword',
            'tenant_schema': 'test_tenant'
        }
        response = self.client.post(self.login_url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_login_wrong_tenant(self):
        """Test login with wrong tenant"""
        data = {
            'username': 'testuser',
            'password': 'testpass123',
            'tenant_schema': 'nonexistent'
        }
        response = self.client.post(self.login_url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_login_missing_tenant(self):
        """Test login without tenant schema"""
        data = {
            'username': 'testuser',
            'password': 'testpass123'
        }
        response = self.client.post(self.login_url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
    
    def test_token_refresh(self):
        """Test token refresh"""
        # First login
        login_data = {
            'username': 'testuser',
            'password': 'testpass123',
            'tenant_schema': 'test_tenant'
        }
        login_response = self.client.post(self.login_url, login_data)
        refresh_token = login_response.data['refresh']
        
        # Refresh token
        refresh_data = {'refresh': refresh_token}
        response = self.client.post(self.refresh_url, refresh_data)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
    
    def test_get_current_user(self):
        """Test getting current user details"""
        # Login first
        login_data = {
            'username': 'testuser',
            'password': 'testpass123',
            'tenant_schema': 'test_tenant'
        }
        login_response = self.client.post(self.login_url, login_data)
        access_token = login_response.data['access']
        
        # Get current user
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')
        response = self.client.get(self.me_url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('user', response.data)
        self.assertIn('jwt_claims', response.data)
        self.assertEqual(response.data['user']['username'], 'testuser')
    
    def test_get_current_user_unauthorized(self):
        """Test getting current user without authentication"""
        response = self.client.get(self.me_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
    
    def test_register_user(self):
        """Test user registration"""
        user_role = Role.objects.create(name=Role.USER)
        data = {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password': 'newpass123',
            'password_confirm': 'newpass123',
            'first_name': 'New',
            'last_name': 'User',
            'tenant_schema': 'test_tenant',
            'role': user_role.id
        }
        response = self.client.post(self.register_url, data)
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('user', response.data)
        self.assertIn('tokens', response.data)
        
        # Verify user was created
        user_exists = User.objects.filter(
            username='newuser',
            tenant=self.tenant
        ).exists()
        self.assertTrue(user_exists)
    
    def test_register_password_mismatch(self):
        """Test registration with mismatched passwords"""
        user_role = Role.objects.create(name=Role.USER)
        data = {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password': 'newpass123',
            'password_confirm': 'different123',
            'tenant_schema': 'test_tenant',
            'role': user_role.id
        }
        response = self.client.post(self.register_url, data)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class PermissionTest(APITestCase):
    """Test custom permission classes"""
    
    def setUp(self):
        """Set up test data"""
        self.client = APIClient()
        self.tenant = Client.objects.create(
            schema_name='test_tenant',
            name='Test Tenant'
        )
        
        # Create roles
        self.admin_role = Role.objects.create(name=Role.ADMIN)
        self.manager_role = Role.objects.create(name=Role.MANAGER)
        self.user_role = Role.objects.create(name=Role.USER)
        
        # Create users with different roles
        self.admin_user = User.objects.create_user(
            username='admin',
            password='pass123',
            tenant=self.tenant,
            role=self.admin_role,
            is_tenant_admin=True
        )
        self.manager_user = User.objects.create_user(
            username='manager',
            password='pass123',
            tenant=self.tenant,
            role=self.manager_role
        )
        self.regular_user = User.objects.create_user(
            username='user',
            password='pass123',
            tenant=self.tenant,
            role=self.user_role
        )
        
        self.permissions_url = reverse('auth:permissions')
    
    def get_token(self, user):
        """Helper to get access token for user"""
        refresh = RefreshToken.for_user(user)
        return str(refresh.access_token)
    
    def test_admin_permissions(self):
        """Test admin user permissions"""
        token = self.get_token(self.admin_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        
        response = self.client.get(self.permissions_url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        permissions = response.data['permissions']
        
        self.assertTrue(permissions['can_delete_documents'])
        self.assertTrue(permissions['can_manage_users'])
        self.assertTrue(permissions['can_manage_tenant'])
        self.assertTrue(permissions['can_view_analytics'])
    
    def test_manager_permissions(self):
        """Test manager user permissions"""
        token = self.get_token(self.manager_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        
        response = self.client.get(self.permissions_url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        permissions = response.data['permissions']
        
        self.assertTrue(permissions['can_delete_documents'])
        self.assertFalse(permissions['can_manage_users'])
        self.assertFalse(permissions['can_manage_tenant'])
        self.assertTrue(permissions['can_view_analytics'])
    
    def test_regular_user_permissions(self):
        """Test regular user permissions"""
        token = self.get_token(self.regular_user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        
        response = self.client.get(self.permissions_url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        permissions = response.data['permissions']
        
        self.assertTrue(permissions['can_upload_documents'])
        self.assertFalse(permissions['can_delete_documents'])
        self.assertFalse(permissions['can_manage_users'])
        self.assertFalse(permissions['can_manage_tenant'])
        self.assertFalse(permissions['can_view_analytics'])


class TenantIsolationTest(TestCase):
    """Test tenant isolation in authentication"""
    
    def setUp(self):
        """Set up test data with multiple tenants"""
        self.tenant1 = Client.objects.create(
            schema_name='tenant1',
            name='Tenant 1'
        )
        self.tenant2 = Client.objects.create(
            schema_name='tenant2',
            name='Tenant 2'
        )
        
        self.role = Role.objects.create(name=Role.USER)
        
        # Same username in different tenants
        self.user1 = User.objects.create_user(
            username='john',
            password='pass123',
            email='john@tenant1.com',
            tenant=self.tenant1,
            role=self.role
        )
        self.user2 = User.objects.create_user(
            username='john',
            password='pass123',
            email='john@tenant2.com',
            tenant=self.tenant2,
            role=self.role
        )
    
    def test_same_username_different_tenants(self):
        """Test that same username can exist in different tenants"""
        self.assertEqual(self.user1.username, self.user2.username)
        self.assertNotEqual(self.user1.id, self.user2.id)
        self.assertNotEqual(self.user1.tenant, self.user2.tenant)
    
    def test_token_contains_correct_tenant(self):
        """Test that JWT token contains correct tenant for each user"""
        # User 1 token
        refresh1 = RefreshToken.for_user(self.user1)
        decoded1 = jwt.decode(
            str(refresh1.access_token),
            settings.SECRET_KEY,
            algorithms=['HS256']
        )
        
        # User 2 token
        refresh2 = RefreshToken.for_user(self.user2)
        decoded2 = jwt.decode(
            str(refresh2.access_token),
            settings.SECRET_KEY,
            algorithms=['HS256']
        )
        
        # Verify tenant isolation
        self.assertEqual(decoded1['schema_name'], 'tenant1')
        self.assertEqual(decoded2['schema_name'], 'tenant2')
        self.assertNotEqual(decoded1['tenant_id'], decoded2['tenant_id'])
