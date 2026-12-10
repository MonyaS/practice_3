from __future__ import annotations

from typing import Annotated

from fastapi import FastAPI, Query
from fastapi.testclient import TestClient

from apps.general.errors import register_handlers
from apps.general.general_docs import ApiModel

app = FastAPI()
register_handlers(app)


class Payload(ApiModel):
    name: str
    count: int = 1


@app.post("/echo/{tag}")
def echo(tag: str, data: Payload) -> dict:
    return {"data": data.to_data(), "tag": tag}


@app.get("/query")
def query(data: Annotated[Payload, Query()]) -> dict:
    return data.to_data()


client = TestClient(app)


def test_body_ok_passes_data_and_path_params():
    response = client.post("/echo/x", json={"name": "a"})
    assert response.status_code == 200
    assert response.json() == {"data": {"name": "a", "count": 1}, "tag": "x"}


def test_body_invalid_json_is_422():
    response = client.post(
        "/echo/x", content="{not json", headers={"content-type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["error"] == "Validation error"


def test_body_schema_error_is_422():
    response = client.post("/echo/x", json={"count": "many"})
    assert response.status_code == 422
    assert "name" in response.json()["details"]
    assert "count" in response.json()["details"]


def test_unknown_fields_are_ignored():
    assert client.post("/echo/x", json={"name": "a", "zzz": 1}).json()["data"] == {
        "name": "a",
        "count": 1,
    }


def test_arguments_loaded_from_query_string():
    assert client.get("/query?name=b&count=3").json() == {"name": "b", "count": 3}
    assert client.get("/query").status_code == 422
