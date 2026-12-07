from marshmallow import Schema, fields, EXCLUDE


class AddDocumentsRequest(Schema):
    file_ids = fields.List(fields.Str(), required=True, metadata={
        "description": "A list of file URLs that must be connected to the assistant."})

    class Meta:
        # This tells Marshmallow to keep fields not defined above
        unknown = EXCLUDE


class DocumentSchema(Schema):
    id = fields.Int(required=True, metadata={"description": "The identifier of the document."})
    assistant_id = fields.Str(required=True, metadata={
        "description": "The identifier of the assistant the document is attached to."})
    milvus_collection = fields.Str(allow_none=True, metadata={
        "description": "Name of the Milvus collection where document vectors are stored."})
    source = fields.Str(allow_none=True, metadata={"description": "Source URL of the document."})
    meta = fields.Dict(allow_none=True, metadata={"description": "Document metadata."})
    status = fields.Str(allow_none=True, metadata={"description": "Document status."})
    created_at = fields.DateTime(allow_none=True, metadata={
        "description": "Timestamp when the document was created."})


class DocumentsListSchema(Schema):
    object = fields.Str(required=True, metadata={"description": "The object type, which is always 'list'."})
    data = fields.List(fields.Nested(DocumentSchema), required=True, metadata={
        "description": "List of documents attached to the assistant."})
