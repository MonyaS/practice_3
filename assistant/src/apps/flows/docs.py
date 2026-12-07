from marshmallow import Schema, fields, EXCLUDE


class CreateStageSchema(Schema):
    name = fields.Str(required=True, metadata={"description": "Stage name."})
    prompt = fields.Str(required=True, metadata={"description": "System prompt used by the agent on this stage."})
    tools = fields.List(
        fields.Str(),
        load_default=list,
        metadata={"description": "Tool keys available on this stage (same keys as assistant tools)."}
    )
    is_initial = fields.Bool(
        load_default=False,
        metadata={"description": "Whether this stage is the entry point of the flow."}
    )

    class Meta:
        unknown = EXCLUDE


class ModifyStageSchema(Schema):
    name = fields.Str(metadata={"description": "Stage name."})
    prompt = fields.Str(metadata={"description": "System prompt used by the agent on this stage."})
    tools = fields.List(fields.Str(), metadata={"description": "Tool keys available on this stage."})
    is_initial = fields.Bool(metadata={"description": "Whether this stage is the entry point of the flow."})

    class Meta:
        unknown = EXCLUDE


class StageResponse(Schema):
    id = fields.Str(metadata={"description": "Stage ID."})
    object = fields.Str(metadata={"description": "Object type."})
    assistant_id = fields.Str(metadata={"description": "Owning assistant ID."})
    name = fields.Str(metadata={"description": "Stage name."})
    prompt = fields.Str(metadata={"description": "Stage system prompt."})
    tools = fields.List(fields.Str(), metadata={"description": "Stage tool keys."})
    is_initial = fields.Bool(metadata={"description": "Whether this stage is the entry point."})
    created_at = fields.Int(metadata={"description": "Creation timestamp."})


class StagesListSchema(Schema):
    object = fields.Str(metadata={"description": "Object type (list)."})
    data = fields.List(fields.Nested(StageResponse), metadata={"description": "Stages."})


class CreateTransitionSchema(Schema):
    to_stage_id = fields.Str(required=True, metadata={"description": "Target stage ID."})
    condition = fields.Str(
        required=True,
        metadata={"description": "Natural-language condition evaluated by the AI router, e.g. 'user provided a phone number'."}
    )
    priority = fields.Int(
        load_default=0,
        metadata={"description": "Order in which conditions are offered to the router (lower first)."}
    )

    class Meta:
        unknown = EXCLUDE


class ModifyTransitionSchema(Schema):
    to_stage_id = fields.Str(metadata={"description": "Target stage ID."})
    condition = fields.Str(metadata={"description": "Natural-language transition condition."})
    priority = fields.Int(metadata={"description": "Router evaluation order (lower first)."})

    class Meta:
        unknown = EXCLUDE


class TransitionResponse(Schema):
    id = fields.Str(metadata={"description": "Transition ID."})
    object = fields.Str(metadata={"description": "Object type."})
    from_stage_id = fields.Str(metadata={"description": "Source stage ID."})
    to_stage_id = fields.Str(metadata={"description": "Target stage ID."})
    condition = fields.Str(metadata={"description": "Natural-language transition condition."})
    priority = fields.Int(metadata={"description": "Router evaluation order."})


class TransitionsListSchema(Schema):
    object = fields.Str(metadata={"description": "Object type (list)."})
    data = fields.List(fields.Nested(TransitionResponse), metadata={"description": "Transitions."})


class FlowInvokeSchema(Schema):
    assistant_id = fields.Str(required=True, metadata={"description": "Assistant whose flow to run."})
    content = fields.Str(required=True, metadata={"description": "User message."})

    class Meta:
        unknown = EXCLUDE


class FlowInvokeResponse(Schema):
    response = fields.Str(metadata={"description": "Agent answer for the current stage."})
    stage_id = fields.Str(metadata={"description": "Stage the thread is on after this message."})
    stage_name = fields.Str(metadata={"description": "Stage name."})
    transitioned_from = fields.Str(
        allow_none=True,
        metadata={"description": "Previous stage ID if the router moved the thread, otherwise null."}
    )
