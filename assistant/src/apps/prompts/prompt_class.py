from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from apps.general.utils import get_list_with_pagination
from apps.prompts.sql_service import (
    add_prompt,
    get_prompt_by_id,
    get_prompts_from_filters,
)
from sql_services.models import PromptModel

if TYPE_CHECKING:
    from apps.assistants.assistant_class import Assistant


class Prompt:
    def __init__(self, prompt_id, text, language, metadata=None, assistant_id=None):
        self.prompt_id = prompt_id
        self.assistant_id = assistant_id
        self.text = text
        self.language = language
        self.metadata = metadata

    @classmethod
    async def create_prompt(cls, data: dict, assistant: Assistant):
        """
        Create prompt object
        :param assistant:
        :param data:
        :return:

        """
        # Create thread obj
        prompt_obj = cls(
            prompt_id=f"pro_{uuid.uuid4()}",
            text=data["text"],
            assistant_id=assistant.assistant_id,
            language=data["language"],
            metadata=data.get("metadata"),
        )
        # Add thread to
        await add_prompt(assistant, prompt_obj)

        return prompt_obj

    @classmethod
    async def get_prompt_from_id(cls, prompt_id):
        """
        Get Message obj from db
        :param prompt_id:
        :return:
        """
        prompt = await get_prompt_by_id(prompt_id=prompt_id)

        if not prompt:
            return None
        prompt_obj = cls.from_db_data(prompt)
        return prompt_obj

    @staticmethod
    async def prompt_list(data: dict) -> dict:
        """
        Get list of messages.
        :param data:
        :return:
        """
        # Create thread obj
        prompts, total_count = await get_prompts_from_filters(
            assistant_id=data["assistant_id"],
            language=data.get("language"),
            limit=data.get("limit"),
            offset=data.get("offset"),
        )

        prompts = [Prompt.from_db_data(prompt) for prompt in prompts]
        prompts_data = [prompt.to_dict() for prompt in prompts]
        return get_list_with_pagination(
            prompts_data, data.get("limit"), data.get("offset"), total_count
        )

    @classmethod
    def from_db_data(cls, data: PromptModel):
        return cls(
            prompt_id=data.prompt_id,
            text=data.prompt,
            language=data.language,
            metadata=data.meta,
        )

    def to_dict(self):
        return {
            "id": self.prompt_id,
            "object": "assistant.prompt",
            "assistant_id": self.assistant_id,
            "text": self.text,
            "language": self.language,
            "metadata": self.metadata,
        }
