from types import SimpleNamespace
from contextlib import nullcontext
from unittest.mock import MagicMock, patch
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework import status

from authentication.models import Role
from .views import list_documents, upload_document


class _OwnedClientsStub:
	def __init__(self, tenants):
		self._tenants = tenants

	def all(self):
		return self._tenants


class _AdministeredStub:
	def __init__(self, ids):
		self._ids = set(ids)

	def filter(self, id=None):  # pylint: disable=unused-argument
		exists = id in self._ids
		return SimpleNamespace(exists=lambda: exists)


class DummyUser:
	def __init__(
		self,
		*,
		user_id=1,
		roles=None,
		is_admin=False,
		tenant_id=None,
		is_approved=False,
		owned_tenants=None,
		administered_ids=None,
	):
		self.is_authenticated = True
		self.id = user_id
		self.roles = set(roles or [])
		self.is_admin = is_admin
		self.tenant_id = tenant_id
		self.is_approved = is_approved
		self.owned_clients = _OwnedClientsStub(owned_tenants or [])
		self._administered_ids = administered_ids or []

	def has_role(self, role):
		return role in self.roles

	@property
	def administered_tenants(self):
		return _AdministeredStub(self._administered_ids)


class DocumentPermissionsTests(TestCase):
	def setUp(self):
		self.factory = APIRequestFactory()
		self.tenant = SimpleNamespace(schema_name="tenant_a", id=1, owner_id=100)
		self.other_tenant = SimpleNamespace(schema_name="tenant_b", id=2, owner_id=200)

	def _build_request(self, user, tenant=None):
		request = self.factory.get("/documents/")
		print(f'build request {request}')
		force_authenticate(request, user=user)
		request.tenant = tenant or self.tenant
		return request

	def test_forbid_non_tenant_admin(self):
		user = DummyUser(roles={Role.REGISTERED_TENANT_USER}, tenant_id=self.tenant.id)
		request = self._build_request(user)
		response = list_documents(request)
		self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

	def test_registered_buyer_must_own_tenant(self):
		user = DummyUser(
			user_id=200,
			roles={Role.REGISTERED_BUYER},
			is_approved=True,
			tenant_id=None,
		)
		request = self._build_request(user)
		response = list_documents(request)
		self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

	@patch("documents.views.Document")
	def test_registered_buyer_owner_allowed(self, mock_document):
		mock_qs = MagicMock()
		mock_qs.order_by.return_value = []
		mock_document.objects.all.return_value = mock_qs

		user = DummyUser(
			user_id=self.tenant.owner_id,
			roles={Role.REGISTERED_BUYER},
			is_approved=True,
			owned_tenants=[self.tenant],
		)
		request = self._build_request(user)
		response = list_documents(request)
		self.assertEqual(response.status_code, status.HTTP_200_OK)

	@patch("documents.views.Document")
	def test_tenant_admin_allowed(self, mock_document):
		mock_qs = MagicMock()
		mock_qs.order_by.return_value = []
		mock_document.objects.all.return_value = mock_qs

		user = DummyUser(
			roles={Role.TENANT_ADMIN},
			tenant_id=self.tenant.id,
			administered_ids=[self.tenant.id],
		)
		request = self._build_request(user)
		response = list_documents(request)
		self.assertEqual(response.status_code, status.HTTP_200_OK)

	@patch("documents.views.Document")
	def test_admin_can_access_any_tenant(self, mock_document):
		mock_qs = MagicMock()
		mock_qs.order_by.return_value = []
		mock_document.objects.all.return_value = mock_qs

		user = DummyUser(roles=set(), is_admin=True)
		request = self._build_request(user, tenant=self.other_tenant)
		response = list_documents(request)
		self.assertEqual(response.status_code, status.HTTP_200_OK)


class DocumentUploadTests(TestCase):
	def setUp(self):
		self.factory = APIRequestFactory()
		self.tenant = SimpleNamespace(schema_name="tenant_a", id=1, owner_id=10)
		self.other_tenant = SimpleNamespace(schema_name="tenant_b", id=2, owner_id=20)
		self.public_tenant = SimpleNamespace(schema_name="public", id=None, owner_id=None)

	def _post_request(self, tenant, data=None, user=None):
		request = self.factory.post("/documents/upload/", data or {}, format="multipart")
		force_authenticate(request, user=user or DummyUser(is_admin=True))
		request.tenant = tenant
		return request

	@patch("documents.views.process_document")
	@patch("documents.views.TenantFileSystemStorage")
	@patch("documents.views.schema_context")
	@patch("documents.views.DocumentUploadSerializer")
	def test_upload_document_uses_tenant_specific_directory(
		self,
		mock_serializer_cls,
		mock_schema_context,
		mock_storage_cls,
		mock_process_document,
	):
		user = DummyUser(is_admin=True)
		mock_process_document.return_value = {
			"chunk_count": 1,
			"faiss_index": "index",
			"replica_path": "replica",
			"metadata_json": {},
		}
		for tenant in (self.tenant, self.other_tenant):
			request = self._post_request(tenant, data={"name": "Doc"}, user=user)

			document = SimpleNamespace(
				id=tenant.id,
				name="Doc",
				file=SimpleNamespace(path=f"/base/{tenant.schema_name}/docs/doc.txt"),
				tenant=tenant,
			)
			serializer_mock = MagicMock()
			serializer_mock.is_valid.return_value = True
			serializer_mock.save.return_value = document
			mock_serializer_cls.return_value = serializer_mock

			expected_schema = tenant.schema_name

			def schema_context_side_effect(schema_name, expected=expected_schema):
				self.assertEqual(schema_name, expected)
				return nullcontext()

			mock_schema_context.side_effect = schema_context_side_effect

			expected_location = f"/storage/{expected_schema}"
			mock_storage_cls.return_value = SimpleNamespace(location=expected_location)

			response = upload_document(request)
			self.assertEqual(response.status_code, status.HTTP_200_OK)
			self.assertEqual(response.data["tenant_schema"], expected_schema)
			serializer_mock.save.assert_called_once_with(uploaded_by=user, tenant=tenant)
			mock_process_document.assert_called_once_with(
				folder_path=expected_location,
				file_path=document.file.path,
				document=document,
			)

			mock_process_document.reset_mock()
			mock_storage_cls.reset_mock()

	@patch("documents.views.DocumentUploadSerializer")
	def test_public_scope_requires_explicit_tenant_schema(self, mock_serializer_cls):
		serializer_mock = MagicMock()
		serializer_mock.is_valid.return_value = True
		mock_serializer_cls.return_value = serializer_mock

		request = self._post_request(self.public_tenant, data={"name": "Doc"})
		response = upload_document(request)
		self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
		self.assertEqual(response.data["detail"], "tenant_schema is required when in public scope")
		serializer_mock.save.assert_not_called()

	@patch("documents.views.process_document")
	@patch("documents.views.TenantFileSystemStorage")
	@patch("documents.views.schema_context")
	@patch("documents.views.Client.objects.get")
	@patch("documents.views.DocumentUploadSerializer")
	def test_public_scope_upload_maps_document_to_requested_tenant(
		self,
		mock_serializer_cls,
		mock_client_get,
		mock_schema_context,
		mock_storage_cls,
		mock_process_document,
	):
		target_tenant = SimpleNamespace(schema_name="tenant_target", id=3, owner_id=99)
		mock_client_get.return_value = target_tenant
		mock_process_document.return_value = {
			"chunk_count": 2,
			"faiss_index": "index",
			"replica_path": "replica",
			"metadata_json": {},
		}

		user = DummyUser(is_admin=True)
		request = self._post_request(
			self.public_tenant,
			data={"name": "Doc", "tenant_schema": target_tenant.schema_name},
			user=user,
		)

		document = SimpleNamespace(
			id=target_tenant.id,
			name="Doc",
			file=SimpleNamespace(path=f"/base/{target_tenant.schema_name}/docs/doc.txt"),
			tenant=target_tenant,
		)
		serializer_mock = MagicMock()
		serializer_mock.is_valid.return_value = True
		serializer_mock.save.return_value = document
		mock_serializer_cls.return_value = serializer_mock

		def schema_context_side_effect(schema_name, expected=target_tenant.schema_name):
			self.assertEqual(schema_name, expected)
			return nullcontext()

		mock_schema_context.side_effect = schema_context_side_effect
		expected_location = f"/storage/{target_tenant.schema_name}"
		mock_storage_cls.return_value = SimpleNamespace(location=expected_location)

		response = upload_document(request)
		self.assertEqual(response.status_code, status.HTTP_200_OK)
		self.assertEqual(response.data["tenant_schema"], target_tenant.schema_name)
		mock_client_get.assert_called_once_with(schema_name=target_tenant.schema_name)
		serializer_mock.save.assert_called_once_with(uploaded_by=user, tenant=target_tenant)
		mock_process_document.assert_called_once_with(
			folder_path=expected_location,
			file_path=document.file.path,
			document=document,
		)

	@patch("documents.views.Client.objects.get")
	@patch("documents.views.DocumentUploadSerializer")
	def test_public_scope_registered_buyer_must_own_target_tenant(
		self,
		mock_serializer_cls,
		mock_client_get,
	):
		target_tenant = SimpleNamespace(schema_name="tenant_target", id=3, owner_id=999)
		mock_client_get.return_value = target_tenant

		serializer_mock = MagicMock()
		serializer_mock.is_valid.return_value = True
		mock_serializer_cls.return_value = serializer_mock

		user = DummyUser(
			user_id=55,
			roles={Role.REGISTERED_BUYER},
			is_approved=True,
		)
		request = self._post_request(
			self.public_tenant,
			data={"name": "Doc", "tenant_schema": target_tenant.schema_name},
			user=user,
		)

		response = upload_document(request)
		self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
		self.assertEqual(response.data["detail"], "Not permitted for this tenant")
		serializer_mock.save.assert_not_called()
		mock_client_get.assert_called_once_with(schema_name=target_tenant.schema_name)

