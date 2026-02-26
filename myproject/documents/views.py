from rest_framework.decorators import api_view, parser_classes
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import status
from django_tenants.files.storage import TenantFileSystemStorage
from django_tenants.utils import schema_context

from authentication.models import Role
from clients.models import Client
from .models import Document
from .serializers import (
    DocumentUploadSerializer,
    DocumentSerializer,
    DocumentFilenameSerializer,
)
from .utils import process_document


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
def upload_document(request):
    """
    Uploads a file, stores it via TenantStorage,
    runs ingestion pipeline, and returns FAISS metadata.
    """

    # Permission: admin OR tenant_admin of target tenant OR registered_buyer owning target tenant
    user = request.user
    request_tenant = getattr(request, "tenant", None)

    is_admin = user.is_authenticated and user.is_admin
    is_registered_buyer = user.is_authenticated and user.has_role(Role.REGISTERED_BUYER) and user.is_approved

    serializer = DocumentUploadSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    # Determine target tenant
    target_tenant = request_tenant
    if request_tenant and request_tenant.schema_name == "public":
        target_schema = request.data.get("tenant_schema") or request.query_params.get("tenant_schema")
        if not target_schema:
            return Response({"detail": "tenant_schema is required when in public scope"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            target_tenant = Client.objects.get(schema_name=target_schema)
        except Client.DoesNotExist:
            return Response({"detail": "Invalid tenant_schema"}, status=status.HTTP_400_BAD_REQUEST)
        # registered_buyer can only upload to owned tenants
        if is_registered_buyer and target_tenant.owner_id != user.id and not is_admin:
            return Response({"detail": "Not permitted for this tenant"}, status=status.HTTP_403_FORBIDDEN)
    elif request_tenant and request_tenant.schema_name != "public":
        # If registered_buyer inside a tenant schema, ensure they own the tenant
        if is_registered_buyer and request_tenant.owner_id != user.id and not is_admin:
            return Response({"detail": "Not permitted for this tenant"}, status=status.HTTP_403_FORBIDDEN)
        target_tenant = request_tenant
    else:
        return Response({"detail": "Tenant resolution failed"}, status=status.HTTP_400_BAD_REQUEST)

    # Final permission check for tenant_admin scope
    if not (_can_manage_in_tenant(user, target_tenant)):
        return Response({"detail": "Not permitted"}, status=status.HTTP_403_FORBIDDEN)

    # Save Document within target tenant schema
    with schema_context(target_tenant.schema_name):
        document = serializer.save(uploaded_by=user, tenant=target_tenant)

        # MUST use .file.path instead of .file
        file_path = document.file.path

        # create an object for filestorage and get the tenant specific media root
        storage = TenantFileSystemStorage()
        tenant_media_root = storage.location
        result = process_document(folder_path=tenant_media_root,file_path=file_path, document=document)

    return Response({
        "message": "Document uploaded & processed successfully",
        "document_id": document.id,
        "document_name": document.name,
        "chunk_count": result["chunk_count"],
        "faiss_index": result["faiss_index"],
        "replica_path": result["replica_path"],
        "metadata_json": result["metadata_json"],
        "tenant_schema": target_tenant.schema_name if target_tenant else None,
    }, status=status.HTTP_200_OK)


def _can_manage_in_tenant(user, tenant):
    """Check if user can CRUD within a given tenant schema."""
    if not user.is_authenticated:
        return False
    if user.is_admin:
        return True
    if user.has_role(Role.TENANT_ADMIN) and (
        user.tenant_id == tenant.id or user.administered_tenants.filter(id=tenant.id).exists()
    ):
        return True
    if user.has_role(Role.REGISTERED_BUYER) and user.is_approved and tenant.owner_id == user.id:
        return True
    return False


def _can_read_filenames(user, tenant):
    """Check if user can read filenames in a tenant schema."""
    if _can_manage_in_tenant(user, tenant):
        return True
    if user.is_authenticated and user.has_role(Role.REGISTERED_TENANT_USER) and user.tenant_id == tenant.id:
        return True
    return False


@api_view(["GET"])
def list_documents(request):
    tenant = getattr(request, "tenant", None)
    user = request.user

    # Public schema aggregation
    if tenant and tenant.schema_name == "public":
        if not (user.is_authenticated and (user.is_admin or (user.has_role(Role.REGISTERED_BUYER) and user.is_approved))):
            return Response({"detail": "Not permitted"}, status=status.HTTP_403_FORBIDDEN)

        # Tenants to aggregate
        tenants_qs = Client.objects.all() if user.is_admin else user.owned_clients.all()
        aggregated = []
        for t in tenants_qs:
            with schema_context(t.schema_name):
                for doc in Document.objects.all():
                    aggregated.append({
                        "id": doc.id,
                        "name": doc.name,
                        "uploaded_at": doc.uploaded_at,
                        "tenant_schema": t.schema_name,
                    })
        return Response(aggregated)

    # Tenant schema list
    if not tenant:
        return Response({"detail": "Tenant not resolved"}, status=status.HTTP_400_BAD_REQUEST)

    if not _can_manage_in_tenant(user, tenant):
        return Response({"detail": "Not permitted"}, status=status.HTTP_403_FORBIDDEN)

    docs = Document.objects.all().order_by("-uploaded_at")
    data = DocumentSerializer(docs, many=True).data
    return Response(data)


@api_view(["GET"])
def retrieve_document(request, pk):
    tenant = getattr(request, "tenant", None)
    user = request.user

    # Public schema aggregation not supported for single doc
    if tenant and tenant.schema_name == "public":
        return Response({"detail": "Use scope list endpoint in public"}, status=status.HTTP_400_BAD_REQUEST)

    if not tenant:
        return Response({"detail": "Tenant not resolved"}, status=status.HTTP_400_BAD_REQUEST)

    if not _can_manage_in_tenant(user, tenant):
        return Response({"detail": "Not permitted"}, status=status.HTTP_403_FORBIDDEN)

    try:
        doc = Document.objects.get(pk=pk)
    except Document.DoesNotExist:
        return Response({"detail": "Not found"}, status=status.HTTP_404_NOT_FOUND)

    return Response(DocumentSerializer(doc).data)


@api_view(["PATCH", "PUT"])
def update_document(request, pk):
    tenant = getattr(request, "tenant", None)
    user = request.user

    if not tenant:
        return Response({"detail": "Tenant not resolved"}, status=status.HTTP_400_BAD_REQUEST)

    if not _can_manage_in_tenant(user, tenant):
        return Response({"detail": "Not permitted"}, status=status.HTTP_403_FORBIDDEN)

    try:
        doc = Document.objects.get(pk=pk)
    except Document.DoesNotExist:
        return Response({"detail": "Not found"}, status=status.HTTP_404_NOT_FOUND)

    serializer = DocumentSerializer(doc, data=request.data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["DELETE"])
def delete_document(request, pk):
    tenant = getattr(request, "tenant", None)
    user = request.user

    if not tenant:
        return Response({"detail": "Tenant not resolved"}, status=status.HTTP_400_BAD_REQUEST)

    if not _can_manage_in_tenant(user, tenant):
        return Response({"detail": "Not permitted"}, status=status.HTTP_403_FORBIDDEN)

    try:
        doc = Document.objects.get(pk=pk)
    except Document.DoesNotExist:
        return Response({"detail": "Not found"}, status=status.HTTP_404_NOT_FOUND)

    doc.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
def list_filenames(request):
    tenant = getattr(request, "tenant", None)
    user = request.user

    # Public scope aggregation for registered_buyer/admin
    if tenant and tenant.schema_name == "public":
        if not (user.is_authenticated and (user.is_admin or (user.has_role(Role.REGISTERED_BUYER) and user.is_approved))):
            return Response({"detail": "Not permitted"}, status=status.HTTP_403_FORBIDDEN)

        tenants_qs = Client.objects.all() if user.is_admin else user.owned_clients.all()
        aggregated = []
        for t in tenants_qs:
            with schema_context(t.schema_name):
                for doc in Document.objects.all():
                    aggregated.append({
                        "id": doc.id,
                        "name": doc.name,
                        "tenant_schema": t.schema_name,
                    })
        return Response(aggregated)

    if not tenant:
        return Response({"detail": "Tenant not resolved"}, status=status.HTTP_400_BAD_REQUEST)

    if not _can_read_filenames(user, tenant):
        return Response({"detail": "Not permitted"}, status=status.HTTP_403_FORBIDDEN)

    docs = Document.objects.all().only("id", "name")
    data = DocumentFilenameSerializer(docs, many=True).data
    return Response(data)
