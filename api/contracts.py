from apiflask import Schema
from apiflask.fields import Boolean, File, Integer, List, String
from apiflask.validators import Range


class FileUploadRequest(Schema):
    file = File(required=True)


class SnippetsRequest(Schema):
    use_types = Boolean(load_default=True)


class DescendentValuesRequest(Schema):
    sources = List(String(), required=True)
    path = List(String(), load_default=[])
    tail = List(String(), load_default=[])
    properties = List(String(), load_default=[])


class SparqlRequest(Schema):
    query = String(required=True)


class PageRequest(Schema):
    limit = Integer(load_default=100, validate=Range(min=1, max=1000))
    offset = Integer(load_default=0, validate=Range(min=0))
