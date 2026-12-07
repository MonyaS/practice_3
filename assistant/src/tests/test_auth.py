from __future__ import annotations


def test_health_is_open(client):
    assert client.get("/health").status_code == 200


def test_no_header_is_401(client):
    response = client.get("/assistants")
    assert response.status_code == 401
    assert response.get_json()["error"] == "Unauthorized"


def test_wrong_token_is_401(client):
    assert (
        client.get("/assistants", headers={"Authorization": "Bearer nope"}).status_code
        == 401
    )


def test_not_bearer_is_401(client):
    assert (
        client.get("/assistants", headers={"Authorization": "test-token"}).status_code
        == 401
    )


def test_right_token_is_200(client, auth):
    assert client.get("/assistants", headers=auth).status_code == 200


def test_empty_server_token_rejects_everything(client, monkeypatch):
    import config

    monkeypatch.setattr(config, "AUTHORIZATION_TOKEN", "")
    assert (
        client.get("/assistants", headers={"Authorization": "Bearer "}).status_code
        == 401
    )
