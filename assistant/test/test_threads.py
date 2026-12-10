import requests

THREAD_PAYLOAD = {
    "messages": [{"role": "user", "content": "Hello"}],
    "metadata": {"source": "test"},
}


class TestCreateThread:
    def test_create_returns_200(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/threads", json=THREAD_PAYLOAD, headers=headers
        )
        assert resp.status_code == 200
        data = resp.json()
        requests.delete(f"{base_url}/threads/{data['id']}", headers=headers)

    def test_create_response_shape(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/threads", json=THREAD_PAYLOAD, headers=headers
        )
        data = resp.json()
        requests.delete(f"{base_url}/threads/{data['id']}", headers=headers)

        assert "id" in data
        assert data["id"].startswith("thread_")
        assert data["object"] == "thread"
        assert "created_at" in data

    def test_create_empty_thread(self, base_url, headers):
        resp = requests.post(f"{base_url}/threads", json={}, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        requests.delete(f"{base_url}/threads/{data['id']}", headers=headers)

    def test_create_thread_with_metadata(self, base_url, headers):
        payload = {"metadata": {"user_id": "u_001", "session": "s_001"}}
        resp = requests.post(f"{base_url}/threads", json=payload, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        requests.delete(f"{base_url}/threads/{data['id']}", headers=headers)


class TestRetrieveThread:
    def test_retrieve_existing(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        resp = requests.get(f"{base_url}/threads/{thread_id}", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["id"] == thread_id

    def test_retrieve_nonexistent_returns_404(self, base_url, headers):
        resp = requests.get(
            f"{base_url}/threads/thread_nonexistent_000", headers=headers
        )
        assert resp.status_code == 404

    def test_retrieve_response_has_messages(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        resp = requests.get(f"{base_url}/threads/{thread_id}", headers=headers)
        data = resp.json()
        assert "messages" in data
        assert isinstance(data["messages"], list)


class TestModifyThread:
    def test_modify_metadata(self, base_url, headers):
        resp = requests.post(f"{base_url}/threads", json={}, headers=headers)
        thread_id = resp.json()["id"]

        modify_resp = requests.post(
            f"{base_url}/threads/{thread_id}",
            json={"metadata": {"updated": "true"}},
            headers=headers,
        )
        assert modify_resp.status_code == 200
        requests.delete(f"{base_url}/threads/{thread_id}", headers=headers)

    def test_modify_nonexistent_returns_404(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/threads/thread_nonexistent_000",
            json={"metadata": {}},
            headers=headers,
        )
        assert resp.status_code == 404


class TestDeleteThread:
    def test_delete_existing(self, base_url, headers):
        resp = requests.post(f"{base_url}/threads", json={}, headers=headers)
        thread_id = resp.json()["id"]

        del_resp = requests.delete(f"{base_url}/threads/{thread_id}", headers=headers)
        assert del_resp.status_code == 200
        data = del_resp.json()
        assert data["id"] == thread_id
        assert data["object"] == "thread.deleted"
        assert data["deleted"] is True

    def test_delete_nonexistent_returns_404(self, base_url, headers):
        resp = requests.delete(
            f"{base_url}/threads/thread_nonexistent_000", headers=headers
        )
        assert resp.status_code == 404

    def test_deleted_thread_not_retrievable(self, base_url, headers):
        resp = requests.post(f"{base_url}/threads", json={}, headers=headers)
        thread_id = resp.json()["id"]
        requests.delete(f"{base_url}/threads/{thread_id}", headers=headers)

        get_resp = requests.get(f"{base_url}/threads/{thread_id}", headers=headers)
        assert get_resp.status_code == 404


class TestListThreadsByAssistant:
    def test_list_returns_200(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        resp = requests.get(
            f"{base_url}/assistants/{assistant_id}/threads", headers=headers
        )
        assert resp.status_code == 200

    def test_list_response_shape(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        resp = requests.get(
            f"{base_url}/assistants/{assistant_id}/threads", headers=headers
        )
        data = resp.json()
        assert data["object"] == "list"
        assert "data" in data
        assert isinstance(data["data"], list)

    def test_list_nonexistent_assistant_returns_404(self, base_url, headers):
        resp = requests.get(
            f"{base_url}/assistants/assistant_nonexistent_000/threads", headers=headers
        )
        assert resp.status_code == 404

    def test_list_with_limit(self, base_url, headers, created_assistant):
        assistant_id = created_assistant["id"]
        resp = requests.get(
            f"{base_url}/assistants/{assistant_id}/threads?limit=1", headers=headers
        )
        data = resp.json()
        assert len(data["data"]) <= 1
