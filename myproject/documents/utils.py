import os
import json
import faiss
import numpy as np
import pdfplumber
import pytesseract
from PIL import Image
from pdf2image import convert_from_path
from django.conf import settings
from .models import DocumentChunk
from sentence_transformers import SentenceTransformer
from django_tenants.files.storage import TenantFileSystemStorage


###############################################
# HELPER FUNCTIONS
###############################################

def extract_text_from_pdf(file_path):
    """Extract normal flowing text from PDF pages."""
    text = ""
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            text += page.extract_text() or ""
    return text


def extract_tables_from_pdf(file_path):
    """Extract tables and convert them to markdown tables."""
    md_tables = ""

    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables()
            for table in tables:
                md_tables += "\n| " + " | ".join(table[0]) + " |\n"
                md_tables += "| " + " | ".join(["---"] * len(table[0])) + " |\n"
                for row in table[1:]:
                    md_tables += "| " + " | ".join(row) + " |\n"
                md_tables += "\n"

    return md_tables


def extract_diagrams(file_path):
    """Extract images from PDF and run OCR to get diagram text."""
    text = ""
    pages = convert_from_path(file_path)

    for img in pages:
        temp_img_path = "temp_ocr_image.png"
        img.save(temp_img_path)

        ocr_text = pytesseract.image_to_string(Image.open(temp_img_path))
        text += "\n[DIAGRAM OCR]: " + ocr_text.strip() + "\n"

        os.remove(temp_img_path)

    return text


def clean_text(text):
    """Normalize text for clean chunking."""
    text = text.replace("-\n", "")
    text = text.replace("\n", " ")
    text = " ".join(text.split())
    return text


def create_read_replica_text(normal_text, tables_md, diagrams_md):
    """Combine all content into one clean markdown replica."""
    replica = "# Read Replica Document\n\n"

    if tables_md.strip():
        replica += "## Extracted Tables\n" + tables_md + "\n"

    if diagrams_md.strip():
        replica += "## Extracted Diagrams\n" + diagrams_md + "\n"

    replica += "## Extracted Text\n" + normal_text + "\n"

    return replica


def save_read_replica(document=None,folder_path='', replica_text=''):
    """
    Save the read-replica .md file inside the SAME tenant media root
    automatically managed by TenantFileSystemStorage.
    """

    # Every tenant has their own MEDIA_ROOT automatically:
    # media/<schema>/...

    replica_dir = os.path.join(folder_path, "read_replicas")
    os.makedirs(replica_dir, exist_ok=True)

    replica_path = os.path.join(replica_dir, f"{document.id}.md")

    with open(replica_path, "w", encoding="utf-8") as f:
        f.write(replica_text)

    return replica_path



def chunk_text(text, max_words=250):
    """Chunk the read-replica into small sections."""
    words = text.split()
    chunks = []
    current = []

    for word in words:
        current.append(word)
        if len(current) >= max_words:
            chunks.append(" ".join(current))
            current = []

    if current:
        chunks.append(" ".join(current))

    return chunks


# Load embedding model once globally
model = SentenceTransformer("all-MiniLM-L6-v2")

def embed_text_local(text: str):
    """Create embedding vector (384 dims)."""
    return model.encode(text).astype("float32")


###############################################
# FAISS HELPERS (NO TENANT LOGIC)
###############################################

def get_faiss_paths(folder_path='',document=None):
    """
    Save FAISS index + metadata inside the tenant-specific media root.
    TenantFileSystemStorage ensures MEDIA_ROOT is already tenant-isolated.
    """
    base = os.path.join(folder_path, "faiss")
    os.makedirs(base, exist_ok=True)

    index_path = os.path.join(base, "index.faiss")
    meta_path = os.path.join(base, "metadata.json")

    return index_path, meta_path


def load_faiss_index(index_path, dim=384):
    if os.path.exists(index_path):
        return faiss.read_index(index_path)
    return faiss.IndexFlatL2(dim)


def load_metadata(meta_path):
    if os.path.exists(meta_path):
        return json.load(open(meta_path))
    return {}


def save_faiss(index, index_path, metadata, meta_path):
    faiss.write_index(index, index_path)
    json.dump(metadata, open(meta_path, "w"))


###############################################
# MAIN DOCUMENT PROCESSOR (FINAL VERSION)
###############################################

def process_document(folder_path='', file_path='', document=None):
    """
    NEW ARCHITECTURE:
    - Chunk stored in DB
    - Embeddings stored only in FAISS
    - faiss_id stored in DB
    """

    #######################################
    # 1. Extract normal text
    #######################################
    normal_text = extract_text_from_pdf(file_path)

    #######################################
    # 2. Extract tables
    #######################################
    tables_md = extract_tables_from_pdf(file_path)

    #######################################
    # 3. Extract OCR diagrams
    #######################################
    diagrams_md = extract_diagrams(file_path)

    #######################################
    # 4. Clean text
    #######################################
    cleaned_normal = clean_text(normal_text)
    cleaned_tables = clean_text(tables_md)
    cleaned_diagrams = clean_text(diagrams_md)

    #######################################
    # 5. Build read-replica
    #######################################
    replica_text = create_read_replica_text(
        cleaned_normal,
        cleaned_tables,
        cleaned_diagrams
    )

    replica_path = save_read_replica(document=document,folder_path=folder_path, replica_text=replica_text)

    #######################################
    # 6. Chunk
    #######################################
    chunks = chunk_text(replica_text)

    #######################################
    # 7. Load FAISS + metadata
    #######################################
    index_path, meta_path = get_faiss_paths(folder_path=folder_path, document=document)
    index = load_faiss_index(index_path, dim=384)
    metadata = load_metadata(meta_path)

    next_faiss_id = index.ntotal  # current FAISS vector count

    #######################################
    # 8. Insert chunks into DB + FAISS
    #######################################
    for chunk in chunks:

        # Store chunk first to DB with correct faiss_id
        chunk_obj = DocumentChunk.objects.create(
            document=document,
            chunk_text=chunk,
            faiss_id=next_faiss_id
        )

        # Generate embedding for FAISS
        vector = embed_text_local(chunk)
        index.add(np.array([vector], dtype=np.float32))

        # Metadata map (optional)
        metadata[str(next_faiss_id)] = chunk_obj.id

        next_faiss_id += 1

    #######################################
    # 9. Save FAISS + metadata
    #######################################
    save_faiss(index, index_path, metadata, meta_path)

    #######################################
    # 10. Return useful data
    #######################################
    return {
        "replica_path": replica_path,
        "chunk_count": len(chunks),
        "faiss_index": index_path,
        "metadata_json": meta_path,
    }
