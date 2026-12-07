from marshmallow import Schema, fields, EXCLUDE

from apps.general.general_docs import ListModelRequest, ListResponseSchema


class PromptSchemaListItem(Schema):
    prompt_id = fields.Str(required=True, metadata={
        "description": "Uniq id of the prompt."
    })
    assistant_id = fields.Str(required=True, metadata={
        "description": "Uniq od of the assistant."
    })
    text = fields.Str(required=True, metadata={
        "description": "Prompt text."
    })
    language = fields.Str(required=True, metadata={
        "description": "Language code for the prompt."
    })
    metadata = fields.Dict(
        load_default={},
        required=False,
        metadata={
            "description": "Set of up to 16 key-value metadata pairs."
        }
    )


class PromptSchema(Schema):
    text = fields.Str(required=True, metadata={
        "description": "Prompt text."
    })
    language = fields.Str(required=False, metadata={
        "description": "Language code for the prompt."
    })
    metadata = fields.Dict(
        load_default={},
        required=False,
        metadata={
            "description": "Set of up to 16 key-value metadata pairs."
        }
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ListPromptsSchema(ListModelRequest):
    assistant_id = fields.Str(
        required=False,
        allow_none=True,
        metadata={
            "description": "Filter prompt by the assistant ID."
        }
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ModifyPromptRequest(Schema):
    text = fields.Str(required=True, metadata={
        "description": "Prompt text."
    })
    language = fields.Str(required=False, metadata={
        "description": "Language code for the prompt."
    })
    metadata = fields.Dict(
        load_default={},
        required=False,
        metadata={
            "description": "Set of up to 16 key-value metadata pairs."
        }
    )


class PromptsListSchema(ListResponseSchema):
    """List of prompts with pagination."""
    data = fields.List(fields.Nested(PromptSchemaListItem), required=True)


class PromptVariableSchema(Schema):
    name = fields.Str(required=True, metadata={
        "description": "Placeholder name used in prompts, e.g. 'company_address' for {company_address}."
    })
    value = fields.Str(required=True, metadata={
        "description": "Default value substituted into prompts."
    })

    class Meta:
        unknown = EXCLUDE


class PromptVariableResponse(Schema):
    object = fields.Str(metadata={"description": "Object type."})
    name = fields.Str(metadata={"description": "Placeholder name."})
    value = fields.Str(metadata={"description": "Default value."})


class PromptVariablesListSchema(Schema):
    object = fields.Str(metadata={"description": "Object type (list)."})
    data = fields.List(fields.Nested(PromptVariableResponse), metadata={"description": "Prompt variables."})
