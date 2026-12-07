from marshmallow import Schema, fields, EXCLUDE


class LoginSchema(Schema):
    email = fields.Str(
        required=True,
        metadata={"description": "User email."}
    )
    password = fields.Str(
        allow_none=True,
        metadata={"description": "User password."}
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class GetModelRequestSchema(Schema):
    provider = fields.Str(
        required=True,
        metadata={"description": "User provider."}
    )

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE

class ProvidersSchema(Schema):
    services = fields.List(fields.String(), metadata={"description": "List of available AI provider names."})


class ToolItemSchema(Schema):
    name = fields.String(metadata={"description": "Tool name."})
    description = fields.String(metadata={"description": "Tool description."})


class ToolsSchema(Schema):
    servers = fields.List(fields.String(), metadata={"description": "List of available MCP server names."})
    tools = fields.List(fields.Nested(ToolItemSchema), metadata={"description": "List of available tools."})


class ExternalSchema(Schema):
    profile_id = fields.Integer(metadata={"description": "ID of the related user profile."})
    ext_type = fields.String(metadata={"description": "Type of the external system."})
    external_id = fields.String(metadata={"description": "User identifier in the external system."})


class ContactSchema(Schema):
    channel = fields.String(metadata={"description": "Contact channel (e.g. phone, email)."})
    value = fields.String(metadata={"description": "Contact value."})
    main = fields.Boolean(metadata={"description": "Whether this is the main contact."})
    disabled = fields.Boolean(metadata={"description": "Whether this contact is disabled."})


class UserProfileSchema(Schema):
    user_id = fields.Integer(metadata={"description": "User ID."})
    login = fields.String(metadata={"description": "User login."})
    type = fields.String(metadata={"description": "Profile type."})
    status = fields.String(metadata={"description": "Profile status."})
    project_id = fields.Integer(metadata={"description": "Project ID."})
    branch_id = fields.Integer(metadata={"description": "Branch ID."})
    division_id = fields.Integer(metadata={"description": "Division ID."})
    photo = fields.String(metadata={"description": "Photo URL."})
    position_id = fields.Integer(metadata={"description": "Position ID."})

    externals = fields.List(fields.Nested(ExternalSchema), metadata={"description": "Linked external system accounts."})
    contacts = fields.List(fields.Nested(ContactSchema), metadata={"description": "User contacts."})

    properties = fields.List(fields.Raw(), metadata={"description": "Additional profile properties."})
    id = fields.Integer(metadata={"description": "Profile ID."})


class UserStorageSchema(Schema):
    firstname = fields.String(metadata={"description": "First name."})
    lastname = fields.String(metadata={"description": "Last name."})
    patronymic = fields.String(metadata={"description": "Patronymic."})
    birthdate = fields.String(metadata={"description": "Birth date."})
    gender = fields.String(metadata={"description": "Gender."})
    branch_id = fields.Integer(metadata={"description": "Branch ID."})
    id = fields.Integer(metadata={"description": "User storage record ID."})


class MeSchema(Schema):
    id = fields.Integer(metadata={"description": "User ID."})
    id_user_storage = fields.Integer(metadata={"description": "User storage record ID."})

    email = fields.String(metadata={"description": "User email."})
    username = fields.String(metadata={"description": "Username."})
    name = fields.String(metadata={"description": "Display name."})

    branch_id = fields.Integer(metadata={"description": "Branch ID."})
    project_id = fields.Integer(metadata={"description": "Project ID."})

    lang = fields.String(metadata={"description": "User language code."})
    profile = fields.String(metadata={"description": "Active profile type."})
    module = fields.String(metadata={"description": "Active module."})
    branch_alias = fields.String(metadata={"description": "Branch alias."})

    rolePerm = fields.Dict(
        keys=fields.String(),
        values=fields.Raw(),
        metadata={"description": "Role permissions grouped by project ID."}
    )
    aggregated = fields.List(fields.Raw(), metadata={"description": "Aggregated projects data."})
    langs = fields.List(fields.Raw(), metadata={"description": "Available languages."})

    user_profiles = fields.Dict(
        keys=fields.String(),
        values=fields.Dict(
            keys=fields.String(),
            values=fields.List(fields.Nested(UserProfileSchema))
        ),
        metadata={"description": "User profiles grouped by project and profile type."}
    )

    user_storage = fields.Nested(UserStorageSchema, metadata={"description": "User personal data."})
    photo = fields.String(metadata={"description": "Photo URL."})


class LanguageSchema(Schema):
    code = fields.String(metadata={"description": "Language code."})
    native = fields.String(metadata={"description": "Language name in its native form."})


class ConfigSchema(Schema):
    id = fields.Integer(metadata={"description": "Project ID."})
    uuid = fields.String(metadata={"description": "Project UUID."})
    currency = fields.String(metadata={"description": "Default currency code."})
    language = fields.String(metadata={"description": "Default language code."})
    type = fields.String(metadata={"description": "Project type."})
    name = fields.String(metadata={"description": "Project name."})
    alias = fields.String(metadata={"description": "Project alias."})
    logo = fields.String(metadata={"description": "Project logo (URL or base64)."})
    domain = fields.String(metadata={"description": "Project domain."})

    is_multilang_branches = fields.Integer(metadata={"description": "Whether branches are multilingual (0/1)."})
    is_aggregated = fields.Integer(metadata={"description": "Whether the project is aggregated (0/1)."})
    has_admin = fields.Integer(metadata={"description": "Whether the project has an admin panel (0/1)."})
    has_frontend = fields.Integer(metadata={"description": "Whether the project has a frontend (0/1)."})

    languages = fields.List(fields.Nested(LanguageSchema), metadata={"description": "Available project languages."})
    currencies = fields.List(fields.Raw(), metadata={"description": "Available project currencies."})
    branches = fields.List(fields.Raw(), metadata={"description": "Project branches."})

    langRestrictions = fields.Boolean(metadata={"description": "Whether language restrictions are enabled."})
