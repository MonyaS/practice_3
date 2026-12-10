import requests


class TestCreateAssistant:
    def test_create_returns_200(self, base_url, headers, assistant_payload):
        resp = requests.post(
            f"{base_url}/assistants", json=assistant_payload, headers=headers
        )
        assert resp.status_code == 200
        data = resp.json()
        requests.delete(f"{base_url}/assistants/{data['id']}", headers=headers)

    def test_create_response_shape(self, base_url, headers, assistant_payload):
        resp = requests.post(
            f"{base_url}/assistants", json=assistant_payload, headers=headers
        )
        data = resp.json()
        requests.delete(f"{base_url}/assistants/{data['id']}", headers=headers)

        assert "id" in data
        assert data["id"].startswith("assistant_")
        assert data["object"] == "assistant"
        assert "created_at" in data
        assert data["name"] == assistant_payload["name"]
        assert data["model"] == assistant_payload["model"]
        assert data["provider"] == assistant_payload["provider"]

    def test_create_without_required_fields_returns_error(self, base_url, headers):
        resp = requests.post(f"{base_url}/assistants", json={}, headers=headers)
        assert resp.status_code in (400, 422, 500)

    def test_create_with_alias(self, base_url, headers, assistant_payload):
        payload = {**assistant_payload, "alias": "test-alias-unique"}
        resp = requests.post(f"{base_url}/assistants", json=payload, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["alias"] == "test-alias-unique"
        requests.delete(f"{base_url}/assistants/{data['id']}", headers=headers)


class TestRetrieveAssistant:
    def test_retrieve_existing(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        resp = requests.get(f"{base_url}/assistants/{assistant_id}", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["id"] == assistant_id

    def test_retrieve_nonexistent_returns_404(self, base_url, headers):
        resp = requests.get(
            f"{base_url}/assistants/assistant_nonexistent_000", headers=headers
        )
        assert resp.status_code == 404

    def test_retrieve_by_alias(self, base_url, headers, assistant_payload):
        alias = "retrieve-by-alias-test"
        payload = {**assistant_payload, "alias": alias}
        resp = requests.post(f"{base_url}/assistants", json=payload, headers=headers)
        data = resp.json()

        resp2 = requests.get(f"{base_url}/assistants/{alias}", headers=headers)
        assert resp2.status_code == 200
        assert resp2.json()["id"] == data["id"]
        requests.delete(f"{base_url}/assistants/{data['id']}", headers=headers)


class TestListAssistants:
    def test_list_returns_200(self, base_url, headers):
        resp = requests.get(f"{base_url}/assistants", headers=headers)
        assert resp.status_code == 200

    def test_list_response_shape(self, base_url, headers):
        resp = requests.get(f"{base_url}/assistants", headers=headers)
        data = resp.json()
        assert data["object"] == "list"
        assert "data" in data
        assert isinstance(data["data"], list)

    def test_list_with_limit(self, base_url, headers):
        resp = requests.get(f"{base_url}/assistants?limit=1", headers=headers)
        data = resp.json()
        assert len(data["data"]) <= 1

    def test_list_with_offset(self, base_url, headers):
        resp_full = requests.get(f"{base_url}/assistants", headers=headers)
        resp_offset = requests.get(f"{base_url}/assistants?offset=1", headers=headers)
        full_ids = [a["id"] for a in resp_full.json()["data"]]
        offset_ids = [a["id"] for a in resp_offset.json()["data"]]
        if len(full_ids) > 1:
            assert full_ids[0] not in offset_ids or offset_ids == full_ids[1:]


class TestModifyAssistant:
    def test_modify_name(self, base_url, headers, assistant_payload):
        resp = requests.post(
            f"{base_url}/assistants", json=assistant_payload, headers=headers
        )
        assistant_id = resp.json()["id"]

        modify_resp = requests.post(
            f"{base_url}/assistants/{assistant_id}",
            json={"name": "Updated Name"},
            headers=headers,
        )
        assert modify_resp.status_code == 200
        assert modify_resp.json()["name"] == "Updated Name"
        requests.delete(f"{base_url}/assistants/{assistant_id}", headers=headers)

    def test_modify_nonexistent_returns_404(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/assistants/assistant_nonexistent_000",
            json={"name": "x"},
            headers=headers,
        )
        assert resp.status_code == 404

    def test_modify_metadata(self, base_url, headers, assistant_payload):
        resp = requests.post(
            f"{base_url}/assistants", json=assistant_payload, headers=headers
        )
        assistant_id = resp.json()["id"]

        modify_resp = requests.post(
            f"{base_url}/assistants/{assistant_id}",
            json={"metadata": {"key": "value"}},
            headers=headers,
        )
        assert modify_resp.status_code == 200
        requests.delete(f"{base_url}/assistants/{assistant_id}", headers=headers)


class TestDeleteAssistant:
    def test_delete_existing(self, base_url, headers, assistant_payload):
        resp = requests.post(
            f"{base_url}/assistants", json=assistant_payload, headers=headers
        )
        assistant_id = resp.json()["id"]

        del_resp = requests.delete(
            f"{base_url}/assistants/{assistant_id}", headers=headers
        )
        assert del_resp.status_code == 200
        data = del_resp.json()
        assert data["id"] == assistant_id
        assert data["object"] == "assistant.deleted"
        assert data["deleted"] is True

    def test_delete_nonexistent_returns_404(self, base_url, headers):
        resp = requests.delete(
            f"{base_url}/assistants/assistant_nonexistent_000", headers=headers
        )
        assert resp.status_code == 404

    def test_deleted_assistant_not_retrievable(
        self, base_url, headers, assistant_payload
    ):
        resp = requests.post(
            f"{base_url}/assistants", json=assistant_payload, headers=headers
        )
        assistant_id = resp.json()["id"]
        requests.delete(f"{base_url}/assistants/{assistant_id}", headers=headers)

        get_resp = requests.get(
            f"{base_url}/assistants/{assistant_id}", headers=headers
        )
        assert get_resp.status_code == 404
