"""Mock-heavy unit tests for authentication module."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from rest_framework import serializers, status
from rest_framework.test import APIRequestFactory, force_authenticate

from authentication import serializers as auth_serializers
from authentication.serializers import (
    CustomRefreshToken,
    TenantAwareTokenObtainPairSerializer,
    RegisterSerializer,
)
from authentication.permissions import (
    IsAdmin,
    IsRegisteredBuyer,
    IsTenantAdmin,
    IsRegisteredTenantUser,
    IsOwnerOrAdmin,
    IsSameTenant,
)
from authentication import views
from authentication.models import Role


class _ValuesListCollection:
    """Minimal helper mimicking Django's values_list for mocks."""

    def __init__(self, values):
        self._values = values

    def values_list(self, *_args, **_kwargs):
        return self._values


class _AdministeredCollection:
    """Mimic ManyToMany manager for administered_tenants."""

    def __init__(self, values):
        self._values = values

    def values_list(self, *_args, **_kwargs):
        return self._values

    def all(self):
        return self._values


class MockRefreshToken(dict):
    """Simple stand-in for RefreshToken to inspect custom claim behavior."""

    def __init__(self, refresh="refresh-token", access="access-token"):
        super().__init__()
        self.access_token = access
        self._refresh = refresh

    def __str__(self):
        return self._refresh


class CustomRefreshTokenTests(SimpleTestCase):
    @patch("authentication.serializers.RefreshToken.for_user")
    def test_for_user_adds_core_claims(self, mock_parent):
        mock_parent.return_value = MockRefreshToken()
        tenant = SimpleNamespace(id=3, name="Tenant", schema_name="tenant")
        user = SimpleNamespace(
            id=1,
            username="alice",
            email="alice@example.com",
            first_name="Alice",
            last_name="Smith",
            tenant=tenant,
            roles=_ValuesListCollection([Role.TENANT_ADMIN, Role.REGISTERED_TENANT_USER]),
            administered_tenants=_AdministeredCollection(["tenant", "other"]),
            is_admin=True,
            is_approved=True,
        )

        token = CustomRefreshToken.for_user(user)

        self.assertEqual(token["user_id"], 1)
        self.assertEqual(token["roles"], [Role.TENANT_ADMIN, Role.REGISTERED_TENANT_USER])
        self.assertEqual(token["schema_name"], "tenant")
        self.assertEqual(token["administered_tenants"], ["tenant", "other"])


class TenantAwareTokenSerializerTests(SimpleTestCase):
    def setUp(self):
        self.valid_payload = {
            "email": "user@example.com",
            "password": "secret123",
            "tenant_schema": "tenant_a",
        }

    @patch("authentication.serializers.CustomRefreshToken.for_user")
    @patch("authentication.serializers.User.objects.get")
    @patch("authentication.serializers.Client.objects.get")
    def test_validate_success(self, client_get, user_get, refresh_get):
        tenant = SimpleNamespace(id=5, name="Tenant A", schema_name="tenant_a")
        client_get.return_value = tenant

        user = MagicMock()
        user.tenant = tenant
        user.is_active = True
        user.is_admin = False
        user.is_approved = True
        user.roles.values_list.return_value = [Role.REGISTERED_TENANT_USER]
        user.check_password.return_value = True
        user_get.return_value = user
        refresh_get.return_value = MockRefreshToken()

        serializer = TenantAwareTokenObtainPairSerializer(data=self.valid_payload)
        self.assertTrue(serializer.is_valid())

        data = serializer.validated_data
        self.assertIn("access", data)
        self.assertEqual(data["tenant"]["schema_name"], "tenant_a")
        self.assertEqual(data["user"]["roles"], [Role.REGISTERED_TENANT_USER])

    @patch("authentication.serializers.Client.objects.get")
    def test_validate_invalid_tenant(self, client_get):
        client_get.side_effect = views.Client.DoesNotExist
        serializer = TenantAwareTokenObtainPairSerializer(data=self.valid_payload)

        with self.assertRaises(serializers.ValidationError):
            serializer.is_valid(raise_exception=True)

    @patch("authentication.serializers.User.objects.get")
    @patch("authentication.serializers.Client.objects.get")
    def test_validate_tenant_mismatch(self, client_get, user_get):
        tenant = SimpleNamespace(schema_name="tenant_a")
        client_get.return_value = tenant

        user = MagicMock()
        user.tenant = SimpleNamespace(schema_name="tenant_b")
        user.check_password.return_value = True
        user.is_active = True
        user_get.return_value = user

        serializer = TenantAwareTokenObtainPairSerializer(data=self.valid_payload)

        with self.assertRaises(serializers.ValidationError):
            serializer.is_valid(raise_exception=True)

    @patch("authentication.serializers.User.objects.get")
    @patch("authentication.serializers.Client.objects.get")
    def test_validate_bad_password(self, client_get, user_get):
        tenant = SimpleNamespace(schema_name="tenant_a")
        client_get.return_value = tenant

        user = MagicMock()
        user.tenant = tenant
        user.check_password.return_value = False
        user.is_active = True
        user_get.return_value = user

        serializer = TenantAwareTokenObtainPairSerializer(data=self.valid_payload)

        with self.assertRaises(serializers.ValidationError):
            serializer.is_valid(raise_exception=True)

    @patch("authentication.serializers.User.objects.get")
    @patch("authentication.serializers.Client.objects.get")
    def test_validate_inactive_user(self, client_get, user_get):
        tenant = SimpleNamespace(schema_name="tenant_a")
        client_get.return_value = tenant

        user = MagicMock()
        user.tenant = tenant
        user.check_password.return_value = True
        user.is_active = False
        user_get.return_value = user

        serializer = TenantAwareTokenObtainPairSerializer(data=self.valid_payload)

        with self.assertRaises(serializers.ValidationError):
            serializer.is_valid(raise_exception=True)


class RegisterSerializerTests(SimpleTestCase):
    def setUp(self):
        filter_patcher = patch.object(
            auth_serializers.User._default_manager,
            "filter",
            return_value=MagicMock(exists=MagicMock(return_value=False)),
        )
        self.addCleanup(filter_patcher.stop)
        self.mock_filter = filter_patcher.start()
        self.mock_filter.return_value.exists.return_value = False

        self.payload = {
            "username": "newuser",
            "email": "user@example.com",
            "password": "Password123",
            "password_confirm": "Password123",
            "first_name": "New",
            "last_name": "User",
        }

    def test_validate_password_mismatch(self):
        data = dict(self.payload)
        data["password_confirm"] = "wrong"
        serializer = RegisterSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("password", serializer.errors)

    @patch("authentication.serializers.User.objects.create")
    @patch("authentication.serializers.Client.objects.get")
    def test_create_assigns_public_tenant_and_role(self, client_get, user_create):
        client_get.return_value = SimpleNamespace(id=1, schema_name="public")
        user = MagicMock()
        user_create.return_value = user

        serializer = RegisterSerializer(data=self.payload)
        self.assertTrue(serializer.is_valid())
        serializer.save()

        client_get.assert_called_once_with(schema_name="public")
        user.set_password.assert_called_once_with("Password123")
        user.grant_role.assert_called_once_with(Role.REGISTERED_USER)


class PermissionTests(SimpleTestCase):
    def make_request(self, user, method="GET"):
        request = MagicMock()
        request.user = user
        request.method = method
        return request

    def test_is_admin(self):
        user = MagicMock(is_authenticated=True, is_admin=True)
        request = self.make_request(user)
        self.assertTrue(IsAdmin().has_permission(request, None))

    def test_is_registered_buyer(self):
        user = MagicMock(is_authenticated=True, is_approved=True)
        user.has_role.return_value = True
        request = self.make_request(user)
        self.assertTrue(IsRegisteredBuyer().has_permission(request, None))

    def test_is_tenant_admin(self):
        user = MagicMock(is_authenticated=True)
        user.is_admin = False
        user.has_role.return_value = True
        request = self.make_request(user)
        self.assertTrue(IsTenantAdmin().has_permission(request, None))

    def test_is_registered_tenant_user(self):
        user = MagicMock(is_authenticated=True)
        user.has_role.return_value = True
        request = self.make_request(user)
        self.assertTrue(IsRegisteredTenantUser().has_permission(request, None))

    def test_is_owner_or_admin_allows_safe_methods(self):
        user = MagicMock(is_authenticated=True, is_admin=False)
        obj = SimpleNamespace(created_by=MagicMock())
        request = self.make_request(user, method="GET")
        self.assertTrue(IsOwnerOrAdmin().has_object_permission(request, None, obj))

    def test_is_owner_or_admin_requires_owner(self):
        owner = MagicMock()
        user = MagicMock(is_authenticated=True, is_admin=False)
        obj = SimpleNamespace(created_by=owner)
        request = self.make_request(user, method="POST")
        self.assertFalse(IsOwnerOrAdmin().has_object_permission(request, None, obj))

    def test_is_same_tenant(self):
        tenant = SimpleNamespace(id=1)
        user = MagicMock(is_authenticated=True, tenant=tenant)
        request = self.make_request(user)
        obj = SimpleNamespace(tenant=tenant)
        self.assertTrue(IsSameTenant().has_object_permission(request, None, obj))


class AuthenticationViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    @patch("authentication.views.RegisterSerializer")
    @patch("authentication.views.CustomRefreshToken.for_user")
    def test_register_user_success(self, refresh_for_user, serializer_cls):
        serializer = serializer_cls.return_value
        serializer.is_valid.return_value = True
        serializer.save.return_value = MagicMock()
        serializer.data = {"id": 1}
        refresh_for_user.return_value = MockRefreshToken()

        request = self.factory.post("/auth/register/", {"username": "new"}, format="json")
        response = views.register_user(request)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("tokens", response.data)

    @patch("authentication.views.RegisterSerializer")
    def test_register_user_invalid_payload(self, serializer_cls):
        serializer = serializer_cls.return_value
        serializer.is_valid.return_value = False
        serializer.errors = {"email": ["invalid"]}

        request = self.factory.post("/auth/register/", {}, format="json")
        response = views.register_user(request)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data, {"email": ["invalid"]})

    @patch("authentication.views.UserSerializer")
    @patch("authentication.views.User.objects.get")
    def test_approve_user_success(self, user_get, user_serializer):
        target = MagicMock(is_approved=False)
        user_get.return_value = target
        user_serializer.return_value.data = {"id": 1}

        request = self.factory.post("/auth/approve/", {}, format="json")
        admin = MagicMock(is_authenticated=True, is_admin=True)
        force_authenticate(request, user=admin)

        response = views.approve_user(request, 1)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        target.grant_role.assert_called_once_with(Role.REGISTERED_BUYER)
        self.assertTrue(target.is_approved)

    @patch("authentication.views.User.objects.get")
    def test_approve_user_missing_user(self, user_get):
        user_get.side_effect = views.User.DoesNotExist

        request = self.factory.post("/auth/approve/", {}, format="json")
        admin = MagicMock(is_authenticated=True, is_admin=True)
        force_authenticate(request, user=admin)

        response = views.approve_user(request, 1)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_get_current_user_includes_claims(self):
        request = self.factory.get("/auth/me/")
        tenant = SimpleNamespace(id=1, name="Tenant", schema_name="tenant")
        user = MagicMock(
            is_authenticated=True,
            id=5,
            username="alice",
            roles=MagicMock(),
            is_admin=False,
            is_approved=True,
            tenant=tenant,
        )
        user.roles.values_list.return_value = [Role.REGISTERED_TENANT_USER]
        force_authenticate(request, user=user)

        with patch("authentication.views.UserSerializer") as serializer_cls:
            serializer_cls.return_value.data = {"username": "alice"}
            response = views.get_current_user(request)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["jwt_claims"]["schema_name"], "tenant")

    @patch("authentication.views.RefreshToken")
    def test_logout_user_success(self, refresh_cls):
        token_instance = MagicMock()
        refresh_cls.return_value = token_instance

        request = self.factory.post("/auth/logout/", {"refresh": "token"}, format="json")
        force_authenticate(request, user=MagicMock(is_authenticated=True))

        response = views.logout_user(request)

        self.assertEqual(response.status_code, status.HTTP_205_RESET_CONTENT)
        token_instance.blacklist.assert_called_once()

    def test_logout_user_missing_token(self):
        request = self.factory.post("/auth/logout/", {}, format="json")
        force_authenticate(request, user=MagicMock(is_authenticated=True))

        response = views.logout_user(request)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_check_permissions_aggregates_flags(self):
        request = self.factory.get("/auth/permissions/")
        user = MagicMock(is_authenticated=True, is_admin=False, is_approved=True)
        user.roles.values_list.return_value = [Role.REGISTERED_TENANT_USER]
        user.has_role.side_effect = lambda role: role == Role.REGISTERED_TENANT_USER
        force_authenticate(request, user=user)

        response = views.check_permissions(request)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["permissions"]["can_chat"])
        self.assertFalse(response.data["permissions"]["can_view_all_tenants"])
