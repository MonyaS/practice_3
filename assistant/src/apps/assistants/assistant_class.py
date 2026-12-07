import uuid
from datetime import datetime
from typing import Dict

from langchain_milvus.vectorstores.milvus import Milvus

from apps.assistants.sql_service import add_assistant, get_assistants_from_filter
from apps.documents.milvus_services.milvus_service import add_vector_store_for_assistant, load_documents_for_assistant, \
    get_vector_store_for_assistant
from apps.documents.sql_service import get_files_for_assistant
from apps.general.utils import get_list_with_pagination
from apps.prompts.prompt_class import Prompt


class Assistant:
    vector_store_obj: Milvus

    def __init__(self, assistant_id, tools, documents, name, description, prompts, model, provider, metadata,
                 subagents=None, parent_id=None, alias=None, assistant_type=None,
                 created_at=None, top_p=1.0, temperature=1.0, max_completion_tokens=None):
        self.assistant_id = assistant_id
        self.alias = alias
        self.assistant_type = assistant_type
        self.tools = tools
        self.documents = documents
        self.name = name
        self.description = description
        self.prompts = prompts
        self.provider = provider
        self.model = model
        self.metadata = metadata
        self.top_p = top_p
        self.temperature = temperature
        self.max_completion_tokens = max_completion_tokens
        self.response_format = "auto"
        self.milvus_collection = assistant_id.replace("-", "_")
        self.parent_id = parent_id
        self.subagents = subagents
        if created_at:
            self.created_at = created_at
        else:
            self.created_at = datetime.now().timestamp()

    @classmethod
    def create_assistant(cls, data: Dict) -> Dict:
        """
        Create assistant object
        :param data:
        :return:
        """
        assistant_obj = cls(
            assistant_id=f"assistant_{uuid.uuid4()}",
            alias=data.get("alias"),
            assistant_type=data.get("assistant_type"),
            tools=data.get("tools", []),
            name=data.get("name"),
            description=data.get("description"),
            parent_id=data.get("parent_id", None),
            prompts=data["prompts"],
            documents=data.get("file_ids", []),
            provider=data["provider"],
            model=data["model"],
            metadata=data.get("metadata", {}),
            top_p=data.get("top_p", 1),
            temperature=data.get("temperature", 1),
            max_completion_tokens=data.get("max_completion_tokens"),
        )
        assistant_obj.vector_store_obj = add_vector_store_for_assistant(assistant_obj.milvus_collection)
        # Add assistant to Db
        add_assistant(assistant_obj)

        # Process files
        document_urls = data.get("file_ids", [])
        if document_urls:
            load_documents_for_assistant(assistant_obj, document_urls)
        # Process prompts
        prompts = data.get("prompts", [])
        prompts_obj = []
        if prompts:
            for prompt in prompts:
                prompts_obj.append(Prompt.create_prompt(prompt, assistant_obj))

        assistant_obj.prompts = prompts_obj

        assistant_obj.documents = get_files_for_assistant(assistant_obj.assistant_id)
        return assistant_obj.to_dict()

    @staticmethod
    def list_assistants(data) -> dict:
        """
        Get list of assistants.
        :return:
        """
        assistants, total_count = get_assistants_from_filter(
            after=data.get('after'),
            before=data.get('before'),
            limit=data.get('limit'),
            order=data.get('order'),
            offset=data.get("offset"),
            assistant_type=data.get("assistant_type"),
            search=data.get("search")
        )
        assistants = [Assistant.from_db_data(assistant) for assistant in assistants]

        assistants_data = [assistant.to_dict() for assistant in assistants]
        return get_list_with_pagination(assistants_data, data.get('limit'), data.get("offset"), total_count)

    @classmethod
    def get_assistant_from_id(cls, assistant_id):
        assistant = get_assistants_from_filter(assistant_id=assistant_id)
        if not assistant:
            return None
        assistant.vector_store_obj = get_vector_store_for_assistant(assistant.milvus_collection)
        return cls.from_db_data(assistant)

    @classmethod
    def from_db_data(cls, assistant):
        assistant_obj = cls(
            assistant_id=assistant.assistant_id,
            alias=assistant.alias,
            assistant_type=assistant.assistant_type,
            parent_id=assistant.parent_id,
            tools=assistant.tools,
            name=assistant.name,
            description=assistant.description,
            model=assistant.model,
            provider=assistant.provider,
            metadata=assistant.meta,
            top_p=assistant.top_p,
            temperature=assistant.temperature,
            max_completion_tokens=assistant.max_completion_tokens,
            documents=assistant.vector_documents,
            subagents=assistant.subagents,
            prompts=assistant.prompts
        )

        # Add milvus storage for assistant
        assistant_obj.vector_store_obj = get_vector_store_for_assistant(assistant_obj.milvus_collection)

        return assistant_obj

    def to_dict(self):
        return {
            "id": self.assistant_id,
            "alias":self.alias,
            "assistant_type": self.assistant_type,
            "parent_id": self.parent_id,
            "object": "assistant",
            "created_at": self.created_at,
            "name": self.name,
            "description": self.description,
            "model": self.model,
            "provider": self.provider,
            "prompts": [prompt.to_dict() for prompt in self.prompts],
            "tools": self.tools,
            "metadata": self.metadata,
            "top_p": self.top_p,
            "temperature": self.temperature,
            "max_completion_tokens": self.max_completion_tokens,
            "response_format": "auto",
            "documents": [document.to_dict() for document in self.documents]
        }

    def __dict__(self):
        return {
            "id": self.assistant_id,
            "alias":self.alias,
            "assistant_type": self.assistant_type,
            "parent_id": self.parent_id,
            "object": "assistant",
            "created_at": self.created_at,
            "name": self.name,
            "description": self.description,
            "model": self.model,
            "provider": self.provider,
            "prompts": [prompt.to_dict() for prompt in self.prompts],
            "tools": self.tools,
            "metadata": self.metadata,
            "top_p": self.top_p,
            "temperature": self.temperature,
            "max_completion_tokens": self.max_completion_tokens,
            "response_format": "auto",
            "documents": [document.to_dict() for document in self.documents]
        }
