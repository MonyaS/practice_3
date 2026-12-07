from __future__ import annotations

from flask import Flask
from marshmallow import Schema, fields

from apps.general.validation import arguments, body


class Payload(Schema):
    name = fields.Str(required=True)
    count = fields.Int(load_default=1)


app = Flask(__name__)


@app.post("/echo/<tag>")
@body(Payload)
def echo(data, tag):
    return {"data": data, "tag": tag}


@app.get("/query")
@arguments(Payload)
def query(data):
    return data


def test_body_ok_passes_data_first_and_path_kwargs_after():
    response = app.test_client().post("/echo/x", json={"name": "a"})
    assert response.status_code == 200
    assert response.get_json() == {"data": {"name": "a", "count": 1}, "tag": "x"}


def test_body_invalid_json_is_422():
    response = app.test_client().post(
        "/echo/x", data="{not json", content_type="application/json"
    )
    assert response.status_code == 422
    assert response.get_json()["error"] == "Validation error"


def test_body_schema_error_is_422():
    response = app.test_client().post("/echo/x", json={"count": "many"})
    assert response.status_code == 422
    assert "name" in response.get_json()["details"]


def test_arguments_loaded_from_query_string():
    assert app.test_client().get("/query?name=b&count=3").get_json() == {
        "name": "b",
        "count": 3,
    }
    assert app.test_client().get("/query").status_code == 422
