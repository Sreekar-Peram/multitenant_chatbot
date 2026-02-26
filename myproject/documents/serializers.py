from rest_framework import serializers
from .models import Document


class DocumentUploadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ["id", "name", "file"]


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ["id", "name", "uploaded_at", "uploaded_by", "tenant", "file"]
        read_only_fields = ["uploaded_at", "uploaded_by", "tenant", "file"]


class DocumentFilenameSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ["id", "name"]

