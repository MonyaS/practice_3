from marshmallow import Schema, fields, validate, validates_schema, ValidationError, EXCLUDE


class AttachmentSchema(Schema):
    """One message attachment.

    Two shapes share this schema:

    * ``file_id`` (+ ``tools``) — the original file_search flow;
    * ``file_url`` (+ ``mime_type``, ``detail``, ``meta``) — a LINK to an image, used
      for video frames. The content is never stored: ``messages.attachments`` is a
      TEXT column (65 535 bytes), so base64 would not fit. The link travels on to
      neuro, which downloads the file and inlines it for the provider.

    ``file_id`` is therefore no longer required — an attachment must carry either
    ``file_id`` or ``file_url``.
    """

    file_id = fields.Str(required=False, metadata={"description": "ID of the attached file."})
    tools = fields.List(fields.Str(), required=False, metadata={
        "description": "List of tools the file should be added to."
    })
    file_url = fields.Str(required=False, metadata={
        "description": "Link to the file (image). Downloaded downstream, not stored."
    })
    mime_type = fields.Str(required=False, metadata={"description": "e.g. image/jpeg."})
    detail = fields.Str(required=False, validate=validate.OneOf(["low", "high", "auto"]), metadata={
        "description": "Resolution hint for vision providers."
    })
    meta = fields.Dict(required=False, metadata={
        "description": "Free-form per-file context. Video frames put the frame second in `t`."
    })

    class Meta:
        # Consumers add fields faster than this schema follows; unknown keys are
        # dropped instead of failing the whole request.
        unknown = EXCLUDE

    @validates_schema
    def check_source(self, data, **kwargs):
        if not data.get("file_id") and not data.get("file_url"):
            raise ValidationError("attachment must have either file_id or file_url")


class ToolResourcesSchema(Schema):
    # Example structure: customize per your tool requirements
    code_interpreter = fields.List(fields.Str(), required=False, metadata={
        "description": "List of file IDs for the code_interpreter tool."
    })
    file_search = fields.List(fields.Str(), required=False, metadata={
        "description": "List of vector store IDs for the file_search tool."
    })


class ResponseFormatSchema(Schema):
    type = fields.Str(
        required=True,
        validate=validate.OneOf(["auto", "json_schema", "json_object"]),
        metadata={"description": "Response format type."}
    )
    json_schema = fields.Dict(
        required=False,
        load_default={},
        metadata={"description": "JSON schema for structured outputs (if type=json_schema)."}
    )


class TruncationStrategySchema(Schema):
    type = fields.Str(required=True, metadata={"description": "Type of truncation strategy."})
    max_tokens = fields.Int(required=False, metadata={"description": "Max tokens to keep."})


class ToolChoiceFunctionSchema(Schema):
    name = fields.Str(required=True)


class ToolChoiceSchema(Schema):
    type = fields.Str(
        required=True,
        validate=validate.OneOf(["none", "auto", "required", "file_search", "function"]),
    )
    function = fields.Nested(ToolChoiceFunctionSchema, required=False)


class ListModelRequest(Schema):
    after = fields.Int(
        required=False,
        allow_none=True,
        metadata={
            "description": "A cursor for use in pagination. after is an object ID that defines your place in the list. For instance, if you make a list request and receive 100 objects, ending with obj_foo, your subsequent call can include after=obj_foo in order to fetch the next page of the list."
        }
    )
    before = fields.Int(
        required=False,
        allow_none=True,
        metadata={
            "description": "A cursor for use in pagination. before is an object ID that defines your place in the list. For instance, if you make a list request and receive 100 objects, starting with obj_foo, your subsequent call can include before=obj_foo in order to fetch the previous page of the list."
        }
    )
    offset = fields.Int(
        required=False,
        load_default=0,
        metadata={
            "description": "Offset for pagination request."
        }
    )
    limit = fields.Int(
        required=False,
        load_default=20,
        validate=validate.Range(min=1, max=100),
        metadata={
            "description": "A limit on the number of objects to be returned. Limit can range between 1 and 100, and the default is 20."
        }
    )
    order = fields.Str(
        required=False,
        load_default="desc",
        validate=validate.OneOf(["asc", "desc"]),
        metadata={
            "description": "Sort order by the created_at timestamp of the objects. asc for ascending order and desc for descending order."
        }
    )
    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class ListResponseSchema(Schema):
    """General schema for paginated list responses."""
    object = fields.Str(required=True, metadata={"description": "The object type, which is always 'list'."})
    data = fields.List(fields.Dict(), required=True, metadata={"description": "List of items."})
    limit = fields.Int(required=True, metadata={"description": "The limit applied to the request."})
    offset = fields.Int(required=True, metadata={"description": "The offset applied to the request."})
    total = fields.Int(required=True, metadata={"description": "Total number of items available."})


class ObjectDeletedSchema(Schema):
    id = fields.Str(required=True)
    object = fields.Str(required=True)
    deleted = fields.Bool(required=True)
