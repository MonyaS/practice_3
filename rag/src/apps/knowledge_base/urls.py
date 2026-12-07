from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.exc import IntegrityError

from apps.common.auth import token_required
from apps.common.responses import error, internal_error
from apps.knowledge_base.docs import (
    CreateKnowledgeBaseRequest,
    KnowledgeBaseSchema,
    KnowledgeBasesListSchema,
    ListKnowledgeBasesRequest,
    ObjectDeletedSchema,
)
from apps.knowledge_base.sql_service import (
    create_knowledge_base,
    delete_knowledge_base,
    get_knowledge_base_by_name,
    list_knowledge_bases,
)

knowledge_base_router = APIRouter(tags=["KnowledgeBase"])


@knowledge_base_router.post(
    "/knowledge_base",
    response_model=KnowledgeBaseSchema,
    status_code=201,
    dependencies=[Depends(token_required)],
)
def create_knowledge_base_view(data: CreateKnowledgeBaseRequest):
    """Create a knowledge base: a named vector database (its chunks live in the shared chunks table,
    keyed by knowledge_base_id)."""
    try:
        if get_knowledge_base_by_name(data.name):
            return error(409, f"Knowledge base '{data.name}' already exists.")
        knowledge_base = create_knowledge_base(
            name=data.name,
            description=data.description,
            external_id=data.external_id,
        )
        return knowledge_base.to_dict()
    except IntegrityError:
        # Lost the race with a concurrent create of the same name
        return error(409, f"Knowledge base '{data.name}' already exists.")
    except Exception as e:
        return internal_error(e, "create knowledge base")


@knowledge_base_router.get(
    "/knowledge_base",
    response_model=KnowledgeBasesListSchema,
    dependencies=[Depends(token_required)],
)
def list_knowledge_bases_view(data: ListKnowledgeBasesRequest = Depends()):
    """List knowledge bases, optionally filtered by external_id."""
    try:
        knowledge_bases = list_knowledge_bases(external_id=data.external_id)
        return {"object": "list", "data": [knowledge_base.to_dict() for knowledge_base in knowledge_bases]}
    except Exception as e:
        return internal_error(e, "list knowledge bases")


@knowledge_base_router.get(
    "/knowledge_base/{name}",
    response_model=KnowledgeBaseSchema,
    dependencies=[Depends(token_required)],
)
def get_knowledge_base_view(name: str):
    """Get knowledge base details by name."""
    try:
        knowledge_base = get_knowledge_base_by_name(name)
        if not knowledge_base:
            return error(404, "Knowledge base not found.")
        return knowledge_base.to_dict()
    except Exception as e:
        return internal_error(e, "get knowledge base")


@knowledge_base_router.delete(
    "/knowledge_base/{name}",
    response_model=ObjectDeletedSchema,
    dependencies=[Depends(token_required)],
)
def delete_knowledge_base_view(name: str):
    """Delete a knowledge base with all its documents and their chunks (FK ON DELETE CASCADE)."""
    try:
        if not delete_knowledge_base(name):
            return error(404, "Knowledge base not found.")
        return {"deleted": True}
    except Exception as e:
        return internal_error(e, "delete knowledge base")
