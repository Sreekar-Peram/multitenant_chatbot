import os
import json
import faiss
import numpy as np
from django.conf import settings
from django_tenants.utils import get_tenant
from sentence_transformers import SentenceTransformer

from documents.models import DocumentChunk


############################################
# LOAD EMBEDDING MODEL (GLOBAL)
############################################

model = SentenceTransformer("all-MiniLM-L6-v2")


def embed_query(text: str):
    """Embed the user query into a 384-dim vector."""
    print(f"[DEBUG] Embedding query: {text}")
    emb = model.encode(text).astype("float32")
    print(f"[DEBUG] Query embedding shape: {emb.shape}\n")
    return emb


############################################
# LOAD FAISS + METADATA
############################################
def get_faiss_paths(tenant) -> tuple[str, str]:
    base = os.path.join(settings.MEDIA_ROOT, f"{tenant.schema_name}/faiss/")
    index_path = os.path.join(base, "index.faiss")
    meta_path  = os.path.join(base, "metadata.json")
    print(f"[DEBUG] FAISS base path: {base}")
    print(f"[DEBUG] FAISS index path: {index_path}")
    print(f"[DEBUG] Metadata path: {meta_path}\n")
    return index_path, meta_path


def load_faiss_and_meta(tenant) -> tuple[int,str]:
    """Load FAISS index + metadata.json for a tenant."""

    print(f"[DEBUG] Loading FAISS for tenant: {tenant.schema_name}")
    index_path, meta_path = get_faiss_paths(tenant)

    if not os.path.exists(index_path):
        raise FileNotFoundError("[DEBUG] ERROR: FAISS index not found for this tenant.")

    print("[DEBUG] Reading FAISS index...")
    index = faiss.read_index(index_path)
    print("[DEBUG] FAISS index loaded.\n")

    if os.path.exists(meta_path):
        print("[DEBUG] Loading metadata.json...")
        metadata = json.load(open(meta_path))
        print(f"[DEBUG] Metadata loaded: {metadata}\n")
    else:
        print("[DEBUG] No metadata.json found — using empty dict.\n")
        metadata = {}

    return index, metadata


############################################
# RETRIEVAL FUNCTION (MAIN RAG)
############################################
def retrieve_relevant_chunks(query: str, tenant, top_k=5) -> list:

    print(f"\n================ RETRIEVE CHUNKS DEBUG ================\n")
    print(f"[DEBUG] Query: {query}")
    print(f"[DEBUG] Tenant: {tenant.schema_name}")
    print(f"[DEBUG] top_k = {top_k}")

    ####################################
    # Embed Query
    ####################################
    query_vec = embed_query(query)
    query_vec = np.array([query_vec]).astype("float32")

    ####################################
    # Load FAISS & Metadata
    ####################################
    index, metadata = load_faiss_and_meta(tenant)
    print(f"[DEBUG] FAISS total vectors: {index.ntotal}\n")

    ####################################
    # FAISS Search
    ####################################
    print("[DEBUG] Performing FAISS search...")
    distances, indices = index.search(query_vec, top_k)
    indices_list = indices[0].tolist()
    distances_list = distances[0].tolist()
    print(f"[DEBUG] Raw FAISS indices: {indices_list}")
    print(f"[DEBUG] Raw FAISS distances: {distances_list}\n")

    ####################################
    # Map FAISS → DB
    ####################################
    results = []

    for faiss_id, dist in zip(indices_list, distances_list):

        if faiss_id == -1:
            print("[DEBUG] Skipping empty FAISS result (-1).")
            continue

        print(f"[DEBUG] Processing FAISS vector ID: {faiss_id}")

        try:
            chunk = DocumentChunk.objects.get(faiss_id=faiss_id)
            print(f"[DEBUG] DB HIT → Chunk ID {chunk.id}")
        except DocumentChunk.DoesNotExist:
            print(f"[DEBUG] DB MISS → No chunk found with faiss_id={faiss_id}")
            continue
        except DocumentChunk.MultipleObjectsReturned:
            print(f"[DEBUG] ERROR → Multiple chunks found for faiss_id={faiss_id} !!!")
            continue

        results.append({
            "faiss_id": faiss_id,
            "chunk_id": chunk.id,
            "distance": float(dist),
            "text": chunk.chunk_text[:200] + "..."  # for log preview
        })

    print(f"\n[DEBUG] Total retrieved chunks: {len(results)}\n")
    print("========================================================\n")

    return results


############################################
# PROMPT BUILDER
############################################
def build_prompt(query, chunks):
    print("[DEBUG] Building final prompt...")
    print(f"[DEBUG] Chunks used: {len(chunks)}")

    context = "\n\n".join([c["text"] for c in chunks])

    prompt = f"""
You are a helpful assistant.

Use ONLY the following context to answer the question.
If the context does not contain the answer, reply "The document does not contain that information."

CONTEXT:
{context}

QUESTION:
{query}

ANSWER:
"""
    print("[DEBUG] Prompt built.\n")
    return prompt.strip()


############################################
# CALL LLM MODEL
############################################
def call_model(prompt: str):
    print("[DEBUG] Sending prompt to Ollama model...")
    import requests

    response = requests.post(
        "http://localhost:11434/api/chat",
        json={
            "model": "gemma3:4b",
            "messages": [{"role": "user", "content": prompt}],
            "stream": False
        }
    )

    data = response.json()
    print("[DEBUG] Model response received.\n")
    return data["message"]["content"]


############################################
# FULL RAG PIPELINE
############################################
def generate_answer(query, file_name, tenant=None) -> dict:

    print("\n================ RAG PIPELINE DEBUG ================\n")

    # Retrieve
    chunks = retrieve_relevant_chunks(query, tenant, top_k=5)

    # Prompt
    prompt = build_prompt(query, chunks)
    print(prompt)
    # Model
    answer = call_model(prompt)
    
    print("[DEBUG] Final answer generated.\n")
    print("================ END RAG DEBUG =======================\n")

    return {
        "query": query,
        "chunks_used": chunks,
        "answer": answer,
    }
