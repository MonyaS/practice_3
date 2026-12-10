from __future__ import annotations

import uuid
from datetime import datetime

from apps.assistants.sql_service import add_assistant, get_assistants_from_filter
from apps.general.utils import get_list_with_pagination
from apps.prompts.prompt_class import Prompt


class Assistant:
    def __init__(
        self,
        assistant_id,
        tools,
        name,
        description,
        prompts,
        model,
        provider,
        metadata,
        alias=None,
        created_at=None,
        top_p=1.0,
        temperature=1.0,
        max_completion_tokens=None,
        rate_limit_per_min=None,
        daily_budget_usd=None,
    ):
        self.assistant_id = assistant_id
        self.alias = alias
        self.tools = tools
        self.name = name
        self.description = description
        self.prompts = prompts
        self.provider = provider
        self.model = model
        self.metadata = metadata
        self.top_p = top_p
        self.temperature = temperature
        self.max_completion_tokens = max_completion_tokens
        self.rate_limit_per_min = rate_limit_per_min
        self.daily_budget_usd = daily_budget_usd
        self.response_format = "auto"
        if created_at:
            self.created_at = created_at
        else:
            self.created_at = datetime.now().timestamp()  # noqa: DTZ005

    @classmethod
    async def create_assistant(cls, data: dict) -> dict:
        """
        Create assistant object
        :param data:
        :return:
        """
        assistant_obj = cls(
            assistant_id=f"assistant_{uuid.uuid4()}",
            alias=data.get("alias"),
            tools=data.get("tools", []),
            name=data.get("name"),
            description=data.get("description"),
            prompts=data["prompts"],
            provider=data["provider"],
            model=data["model"],
            metadata=data.get("metadata", {}),
            top_p=data.get("top_p", 1),
            temperature=data.get("temperature", 1),
            max_completion_tokens=data.get("max_completion_tokens"),
            rate_limit_per_min=data.get("rate_limit_per_min"),
            daily_budget_usd=data.get("daily_budget_usd"),
        )
        # Add assistant to Db
        await add_assistant(assistant_obj)

        # Process prompts
        prompts = data.get("prompts", [])
        prompts_obj = []
        if prompts:
            for prompt in prompts:
                prompts_obj.append(await Prompt.create_prompt(prompt, assistant_obj))

        assistant_obj.prompts = prompts_obj
        return assistant_obj.to_dict()

    @staticmethod
    async def list_assistants(data) -> dict:
        """
        Get list of assistants.
        :return:
        """
        assistants, total_count = await get_assistants_from_filter(
            after=data.get("after"),
            before=data.get("before"),
            limit=data.get("limit"),
            order=data.get("order"),
            offset=data.get("offset"),
            search=data.get("search"),
        )
        assistants = [Assistant.from_db_data(assistant) for assistant in assistants]

        assistants_data = [assistant.to_dict() for assistant in assistants]
        return get_list_with_pagination(
            assistants_data, data.get("limit"), data.get("offset"), total_count
        )

    @classmethod
    async def get_assistant_from_id(cls, assistant_id):
        assistant = await get_assistants_from_filter(assistant_id=assistant_id)
        if not assistant:
            return None
        return cls.from_db_data(assistant)

    @classmethod
    def from_db_data(cls, assistant):
        assistant_obj = cls(
            assistant_id=assistant.assistant_id,
            alias=assistant.alias,
            tools=assistant.tools,
            name=assistant.name,
            description=assistant.description,
            model=assistant.model,
            provider=assistant.provider,
            metadata=assistant.meta,
            top_p=assistant.top_p,
            temperature=assistant.temperature,
            max_completion_tokens=assistant.max_completion_tokens,
            rate_limit_per_min=assistant.rate_limit_per_min,
            daily_budget_usd=assistant.daily_budget_usd,
            prompts=assistant.prompts,
        )

        return assistant_obj

    def to_dict(self):
        return {
            "id": self.assistant_id,
            "alias": self.alias,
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
            "rate_limit_per_min": self.rate_limit_per_min,
            "daily_budget_usd": self.daily_budget_usd,
            "response_format": "auto",
        }

    def __dict__(self):
        return {
            "id": self.assistant_id,
            "alias": self.alias,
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
            "rate_limit_per_min": self.rate_limit_per_min,
            "daily_budget_usd": self.daily_budget_usd,
            "response_format": "auto",
        }
