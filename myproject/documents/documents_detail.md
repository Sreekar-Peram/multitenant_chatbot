# Documents Application - Technical Documentation

## Purpose

The **Documents** application is a core component of the multi-tenant chatbot system that handles document management, ingestion, and processing for RAG (Retrieval Augmented Generation) functionality. It provides tenant-isolated document storage, processing, and retrieval capabilities with fine-grained permission controls.

### Core Objectives
1. **Multi-Tenant Document Management**: Isolated document storage and processing per tenant schema
2. **Advanced Document Processing**: Extract text, tables, and diagrams from PDF documents
3. **RAG-Ready Architecture**: Chunk documents and create FAISS vector embeddings for semantic search
4. **Role-Based Access Control**: Granular permissions for document operations across different user roles
5. **Read Replica Generation**: Create markdown replicas of documents for improved readability and processing

---

## Key Features

### 1. Document Upload & Storage
- **Tenant-Isolated Storage**: Uses `TenantFileSystemStorage` to ensure each tenant's documents are stored in separate directories
- **File Management**: Automatically handles file uploads with proper tenant context
- **Metadata Tracking**: Records uploader, upload timestamp, and tenant association for each document
- **Cross-Schema Upload Support**: Admins and registered buyers can upload documents to multiple tenant schemas from the public schema

### 2. Document Processing Pipeline

#### a. Multi-Format Text Extraction
- **Normal Text Extraction**: Extracts flowing text from PDF pages using `pdfplumber`
- **Table Extraction**: Converts PDF tables into markdown format for structured data preservation
- **Diagram OCR**: Uses `pdf2image` and `pytesseract` to extract text from diagrams and images within PDFs
- **Text Normalization**: Cleans and normalizes extracted text for consistent chunking

#### b. Read Replica Generation
- Creates comprehensive markdown replicas combining:
  - Extracted tables (in markdown format)
  - Diagram OCR text (labeled as DIAGRAM OCR)
  - Normal flowing text
- Stored in `media/<tenant_schema>/read_replicas/<document_id>.md`
- Provides human-readable version of processed documents

#### c. Intelligent Chunking
- Splits documents into semantic chunks (default: 250 words per chunk)
- Preserves context while maintaining manageable chunk sizes
- Optimized for embedding and retrieval operations

#### d. Vector Embeddings & FAISS Integration
- **Embedding Model**: Uses `SentenceTransformer` with "all-MiniLM-L6-v2" (384 dimensions)
- **FAISS Index**: Creates and maintains tenant-specific FAISS indices for semantic search
- **Dual Storage Strategy**:
  - **Database**: Stores chunk text and FAISS ID mapping in `DocumentChunk` model
  - **FAISS**: Stores only embeddings for efficient similarity search
- **Index Structure**: `media/<tenant_schema>/faiss/index.faiss`
- **Metadata Tracking**: Maps FAISS vector IDs to database chunk IDs via `metadata.json`

### 3. Permission System

The application implements a sophisticated multi-level permission system:

#### Permission Levels

**Document Management (_can_manage_in_tenant)**
- **Admin**: Full access to all tenants and documents
- **Tenant Admin**: Access to documents in assigned tenants
- **Registered Buyer**: Access to documents in owned tenants (if approved)

**Read Filenames Only (_can_read_filenames)**
- Includes all document management permissions, plus:
- **Registered Tenant User**: Can read document filenames within their tenant

#### Permission Checks by Operation
- **Upload**: Requires management permissions for target tenant
- **List/Retrieve/Update/Delete**: Requires management permissions
- **List Filenames**: Requires read filename permissions (less restrictive)

### 4. API Endpoints

| Endpoint | Method | Purpose | Permission Required |
|----------|--------|---------|---------------------|
| `/upload/` | POST | Upload and process a new document | manage_in_tenant |
| `/` | GET | List all documents in tenant | manage_in_tenant |
| `/filenames/` | GET | List document names only | read_filenames |
| `/<id>/` | GET | Retrieve specific document details | manage_in_tenant |
| `/<id>/update/` | PATCH/PUT | Update document metadata | manage_in_tenant |
| `/<id>/delete/` | DELETE | Delete document and associated data | manage_in_tenant |

### 5. Public Schema Aggregation

When accessed from the public schema, the application provides cross-tenant views:
- **Admins**: View documents from all tenants
- **Registered Buyers**: View documents from owned tenants only
- Returns tenant schema information with each document
- Useful for centralized document management and overview

### 6. Data Models

#### Document Model
- **file**: Tenant-isolated file storage field
- **name**: Document display name
- **embedded_text**: Reserved field for future full-text storage
- **uploaded_at**: Timestamp of upload
- **uploaded_by**: Foreign key to TenantUser
- **tenant**: Foreign key to Client (tenant association)

#### DocumentChunk Model
- **document**: Foreign key to parent Document
- **chunk_text**: Actual text content of the chunk
- **faiss_id**: Integer ID linking to FAISS vector index
- **created_at**: Timestamp of chunk creation

---

## Technical Architecture

### Processing Workflow
```
1. Upload Document (via API)
   ↓
2. Save to TenantFileSystemStorage
   ↓
3. Extract Text (normal text, tables, diagrams with OCR)
   ↓
4. Clean & Normalize Text
   ↓
5. Generate Read Replica (markdown)
   ↓
6. Chunk Text (250 words per chunk)
   ↓
7. Create Embeddings (SentenceTransformer)
   ↓
8. Store in Database (DocumentChunk with faiss_id)
   ↓
9. Add to FAISS Index (vector embeddings)
   ↓
10. Save FAISS Index & Metadata
   ↓
11. Return Processing Results
```

### Tenant Isolation Strategy
- **Schema-Based Isolation**: Each tenant has its own database schema
- **File System Isolation**: `media/<schema_name>/` directory structure
- **Context Management**: Uses `schema_context()` for cross-schema operations
- **FAISS Isolation**: Separate index files per tenant

### Storage Structure
```
media/
├── <tenant_schema_1>/
│   ├── docs/                      # Original uploaded documents
│   ├── read_replicas/             # Markdown read replicas
│   │   └── <document_id>.md
│   └── faiss/                     # Vector indices
│       ├── index.faiss            # FAISS vector index
│       └── metadata.json          # FAISS ID to chunk ID mapping
├── <tenant_schema_2>/
│   └── ...
```

---

## Dependencies

### Python Packages
- `djangorestframework` - REST API framework
- `django-tenants` - Multi-tenancy support
- `pdfplumber` - PDF text extraction
- `pdf2image` - PDF to image conversion
- `pytesseract` - OCR for diagram text extraction
- `Pillow (PIL)` - Image processing
- `sentence-transformers` - Text embedding generation
- `faiss-cpu` or `faiss-gpu` - Vector similarity search
- `numpy` - Numerical operations for embeddings

### System Requirements
- **Tesseract OCR**: Must be installed on the system for diagram text extraction
- **Poppler**: Required by `pdf2image` for PDF rendering

---

## Security Considerations

1. **Tenant Isolation**: Strict schema-based separation prevents cross-tenant data access
2. **Permission Checks**: Every endpoint validates user permissions before operations
3. **File Upload Validation**: Serializer validates file uploads
4. **User Attribution**: All documents track the uploader for audit trails
5. **Approved Users Only**: Registered buyers must be approved to upload documents

---

## Future Enhancements

### Potential Improvements
1. **File Type Support**: Extend beyond PDF (DOCX, TXT, HTML, etc.)
2. **Async Processing**: Move heavy processing to background tasks (Celery)
3. **Batch Upload**: Support multiple file uploads in a single request
4. **Document Versioning**: Track document versions and changes
5. **Advanced Chunking**: Implement semantic chunking strategies
6. **Chunk Overlap**: Add overlapping chunks for better context preservation
7. **Document Deletion Cleanup**: Automatically clean up FAISS entries when documents are deleted
8. **Search API**: Expose semantic search endpoint using FAISS
9. **Document Preview**: Generate thumbnails or previews of documents
10. **Full-Text Search**: Implement PostgreSQL full-text search alongside FAISS

---

## Usage Examples

### Uploading a Document
```bash
# From within a tenant schema
curl -X POST "http://localhost:8000/documents/upload/" \
  -H "Authorization: Bearer <token>" \
  -F "file=@document.pdf" \
  -F "name=My Document"

# From public schema (specify target tenant)
curl -X POST "http://localhost:8000/documents/upload/" \
  -H "Authorization: Bearer <token>" \
  -F "file=@document.pdf" \
  -F "name=My Document" \
  -F "tenant_schema=tenant_xyz"
```

### Listing Documents
```bash
# List all documents in current tenant
curl -X GET "http://localhost:8000/documents/" \
  -H "Authorization: Bearer <token>"

# List document filenames (accessible to more roles)
curl -X GET "http://localhost:8000/documents/filenames/" \
  -H "Authorization: Bearer <token>"
```

### Retrieving a Specific Document
```bash
curl -X GET "http://localhost:8000/documents/1/" \
  -H "Authorization: Bearer <token>"
```

### Deleting a Document
```bash
curl -X DELETE "http://localhost:8000/documents/1/delete/" \
  -H "Authorization: Bearer <token>"
```

---

## Integration with RAG System

The documents application is designed to integrate seamlessly with RAG-based chatbot functionality:

1. **Document Processing**: Automatically prepares documents for retrieval
2. **Vector Storage**: FAISS indices enable semantic search
3. **Chunk Retrieval**: DocumentChunk model allows fetching relevant context
4. **Metadata Mapping**: Links FAISS vectors back to source documents
5. **Tenant Awareness**: Ensures chat responses only use tenant-specific documents

### RAG Query Flow (External Integration)
```
1. User Query → Embedding
2. FAISS Similarity Search (tenant-specific index)
3. Retrieve Top-K FAISS IDs
4. Map FAISS IDs → DocumentChunk IDs (via metadata.json)
5. Fetch Chunks from Database
6. Build Context for LLM
7. Generate Response
```

---

## Maintenance & Operations

### Monitoring
- Track document upload success/failure rates
- Monitor FAISS index size growth per tenant
- Log processing times for performance optimization

### Cleanup Operations
- Implement periodic cleanup of orphaned FAISS entries
- Archive or purge old documents based on retention policies
- Monitor disk usage in media directories

### Backup Recommendations
- Regular backups of tenant database schemas
- File system backups of media directories (documents + FAISS indices)
- Separate backup retention for critical vs. non-critical tenants

---

## Known Limitations

1. **PDF-Only Support**: Currently only processes PDF files
2. **Synchronous Processing**: Document processing blocks the API response
3. **No Automatic Cleanup**: Deleting documents doesn't clean up FAISS entries automatically
4. **Fixed Chunk Size**: 250-word chunks may not be optimal for all document types
5. **OCR Dependency**: Requires system-level Tesseract installation
6. **Memory Usage**: Large documents may cause high memory consumption during processing
7. **No Duplicate Detection**: Doesn't prevent uploading the same document multiple times

---

## Conclusion

The Documents application provides a robust, tenant-aware document management and processing system that serves as the foundation for RAG-based chatbot functionality. Its comprehensive permission system, advanced PDF processing capabilities, and FAISS integration make it a powerful tool for multi-tenant knowledge management systems.
