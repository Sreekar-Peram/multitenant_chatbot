from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from rest_framework import status
from rest_framework.test import APIRequestFactory, force_authenticate

from authentication.models import Role
from .views import (
	create_tenant,
	register_tenant_user,
	list_my_tenants,
	get_tenant_details,
	regenerate_registration_key,
)


class _RelatedCollection:
	"""Simple helper mimicking Django related managers."""

	def __init__(self, items=None):
		self._items = items or []

	def all(self):
		return self._items


class DummyUser:
	def __init__(
		self,
		*,
		user_id=1,
		roles=None,
		is_admin=False,
		is_approved=False,
		administered=None,
	):
		self.id = user_id
		self.is_authenticated = True
		self.roles = set(roles or [])
		self.is_admin = is_admin
		self.is_approved = is_approved
		self.administered_tenants = _RelatedCollection(administered)

	def has_role(self, role):
		return role in self.roles


class ClientsViewTests(SimpleTestCase):
	def setUp(self):
		self.factory = APIRequestFactory()

	def _post(self, path, data=None, user=None):
		request = self.factory.post(path, data or {}, format='json')
		if user:
			force_authenticate(request, user=user)
		return request

	def _get(self, path, user=None):
		request = self.factory.get(path)
		if user:
			force_authenticate(request, user=user)
		return request

	def test_create_tenant_requires_approved_buyer(self):
		user = DummyUser(roles={Role.REGISTERED_BUYER}, is_approved=False)
		request = self._post('/clients/create/', {'name': 'Acme'}, user=user)
		response = create_tenant(request)
		self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
		self.assertIn('error', response.data)

	@patch('clients.views.CreateTenantSerializer')
	def test_create_tenant_success(self, serializer_cls):
		user = DummyUser(roles={Role.REGISTERED_BUYER}, is_approved=True)
		request = self._post('/clients/create/', {'name': 'Acme'}, user=user)

		serializer = serializer_cls.return_value
		serializer.is_valid.return_value = True
		serializer.save.return_value = SimpleNamespace(
			id=10,
			name='Acme',
			schema_name='acme',
			registration_key='key123'
		)

		response = create_tenant(request)
		self.assertEqual(response.status_code, status.HTTP_201_CREATED)
		self.assertEqual(response.data['tenant']['schema_name'], 'acme')
		serializer_cls.assert_called_once()

	@patch('clients.views.UserSerializer')
	@patch('clients.views.CustomRefreshToken')
	@patch('clients.views.TenantUserRegisterSerializer')
	def test_register_tenant_user_success(self, serializer_cls, token_cls, user_serializer_cls):
		request = self._post('/clients/register/', {'username': 'foo'})

		serializer = serializer_cls.return_value
		serializer.is_valid.return_value = True
		fake_user = SimpleNamespace(id=5)
		serializer.save.return_value = fake_user

		class DummyRefresh:
			def __init__(self):
				self.access_token = 'access123'
			def __str__(self):
				return 'refresh123'

		token_cls.for_user.return_value = DummyRefresh()
		user_serializer_cls.return_value.data = {'id': 5}

		response = register_tenant_user(request)
		self.assertEqual(response.status_code, status.HTTP_201_CREATED)
		self.assertEqual(response.data['tokens']['access'], 'access123')

	def test_list_my_tenants_returns_serialized_data(self):
		user = DummyUser(roles={Role.TENANT_ADMIN}, administered=[SimpleNamespace(name='A')])
		request = self._get('/clients/my-tenants/', user=user)

		with patch('clients.views.ClientSerializer') as serializer_cls:
			serializer_cls.return_value.data = [{'name': 'A'}]
			response = list_my_tenants(request)

		self.assertEqual(response.status_code, status.HTTP_200_OK)
		self.assertEqual(response.data['tenants'], [{'name': 'A'}])

	@patch('clients.views.Client')
	def test_get_tenant_details_denied_without_permission(self, client_cls):
		tenant = SimpleNamespace(schema_name='acme')
		user = DummyUser(roles=set(), administered=[])
		client_cls.objects.get.return_value = tenant

		request = self._get('/clients/acme/', user=user)
		response = get_tenant_details(request, 'acme')
		self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

	@patch('clients.views.ClientSerializer')
	@patch('clients.views.Client')
	def test_get_tenant_details_allowed_for_admin(self, client_cls, serializer_cls):
		tenant = SimpleNamespace(schema_name='acme')
		client_cls.objects.get.return_value = tenant
		serializer_cls.return_value.data = {'schema_name': 'acme'}

		user = DummyUser(is_admin=True)
		request = self._get('/clients/acme/', user=user)
		response = get_tenant_details(request, 'acme')
		self.assertEqual(response.status_code, status.HTTP_200_OK)
		self.assertEqual(response.data['tenant']['schema_name'], 'acme')

	@patch('clients.views.Client')
	def test_regenerate_key_denied_for_non_admin(self, client_cls):
		tenant = MagicMock(schema_name='acme', registration_key='old')
		client_cls.objects.get.return_value = tenant
		user = DummyUser(administered=[])
		request = self._post('/clients/acme/regenerate-key/', user=user)

		response = regenerate_registration_key(request, 'acme')
		self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
		self.assertFalse(tenant.regenerate_registration_key.called)

	@patch('clients.views.Client')
	def test_regenerate_key_success(self, client_cls):
		tenant = MagicMock(schema_name='acme', registration_key='newkey')
		client_cls.objects.get.return_value = tenant
		user = DummyUser(administered=[tenant])
		request = self._post('/clients/acme/regenerate-key/', user=user)

		response = regenerate_registration_key(request, 'acme')
		self.assertEqual(response.status_code, status.HTTP_200_OK)
		tenant.regenerate_registration_key.assert_called_once()

