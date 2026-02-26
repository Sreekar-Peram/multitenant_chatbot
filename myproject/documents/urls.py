from django.urls import path
from .views import (
    upload_document,
    list_documents,
    retrieve_document,
    update_document,
    delete_document,
    list_filenames,
)

urlpatterns = [
    path("upload/", upload_document, name="upload-document"),
    path("", list_documents, name="document-list"),
    path("filenames/", list_filenames, name="document-filenames"),
    path("<int:pk>/", retrieve_document, name="document-detail"),
    path("<int:pk>/update/", update_document, name="document-update"),
    path("<int:pk>/delete/", delete_document, name="document-delete"),
]
