from django.shortcuts import render

# Create your views here.
from rest_framework.decorators import api_view
from rest_framework.response import Response
from django_tenants.utils import get_tenant

from .rag import generate_answer


@api_view(["POST"])
def chat(request):
    """
    Main RAG chat endpoint.
    1. Takes 'query' from request
    2. Uses tenant-specific FAISS index
    3. Returns model-generated answer
    """
    query: str = request.data.get("query")
    file_name: str = request.data.get("file")

    if not query: 
        return Response({"error": "Query is required."}, status=400)

    tenant = get_tenant(request)

    try:
        result = generate_answer(query, file_name, tenant)
    except Exception as e:
        return Response({"error": str(e)}, status=500)

    return Response(result, status=200)
