from django.db import models
from django.conf import settings
from django_tenants.files.storage import TenantFileSystemStorage
from clients.models import Client

class Document(models.Model):
    file = models.FileField(upload_to="docs/", storage=TenantFileSystemStorage())
    name = models.CharField(max_length=255)
    embedded_text = models.TextField(blank=True, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documents_uploaded",
    )
    tenant = models.ForeignKey(
        Client,
        on_delete=models.CASCADE,
        related_name="documents",
        null=True,
        blank=True,
    )

    def __str__(self):
        return self.name


class DocumentChunk(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    chunk_text = models.TextField()
    faiss_id = models.IntegerField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Chunk {self.faiss_id}"
