import pytest
import requests


class TestCreateMessage:
    def test_create_returns_200(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        payload = {"role": "user", "content": "Test message"}
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/messages", json=payload, headers=headers
        )
        assert resp.status_code == 200

    def test_create_response_shape(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        payload = {"role": "user", "content": "Shape test message"}
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/messages", json=payload, headers=headers
        )
        data = resp.json()
        assert "id" in data
        assert data["id"].startswith("msg_")
        assert data["object"] == "thread.message"
        assert data["thread_id"] == thread_id
        assert data["role"] == "user"
        assert data["content"] == "Shape test message"

    def test_create_in_nonexistent_thread_returns_404(self, base_url, headers):
        resp = requests.post(
            f"{base_url}/threads/thread_nonexistent_000/messages",
            json={"role": "user", "content": "Hi"},
            headers=headers,
        )
        assert resp.status_code == 404

    def test_create_assistant_role_message(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        payload = {"role": "assistant", "content": "I am assistant"}
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/messages", json=payload, headers=headers
        )
        assert resp.status_code == 200
        assert resp.json()["role"] == "assistant"


class TestListMessages:
    def test_list_returns_200(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        resp = requests.get(f"{base_url}/threads/{thread_id}/messages", headers=headers)
        assert resp.status_code == 200

    def test_list_response_shape(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        resp = requests.get(f"{base_url}/threads/{thread_id}/messages", headers=headers)
        data = resp.json()
        assert data["object"] == "list"
        assert "data" in data
        assert isinstance(data["data"], list)

    def test_list_in_nonexistent_thread_returns_404(self, base_url, headers):
        resp = requests.get(
            f"{base_url}/threads/thread_nonexistent_000/messages", headers=headers
        )
        assert resp.status_code == 404

    def test_list_with_limit(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        resp = requests.get(
            f"{base_url}/threads/{thread_id}/messages?limit=1", headers=headers
        )
        data = resp.json()
        assert len(data["data"]) <= 1

    def test_list_order_desc(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        resp = requests.get(
            f"{base_url}/threads/{thread_id}/messages?order=desc", headers=headers
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        if len(data) >= 2:
            assert data[0]["created_at"] >= data[1]["created_at"]


class TestRetrieveMessage:
    @pytest.fixture()
    def created_message(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        payload = {"role": "user", "content": "Retrieve me"}
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/messages", json=payload, headers=headers
        )
        return resp.json(), thread_id

    def test_retrieve_existing(self, base_url, headers, created_message):
        message, thread_id = created_message
        message_id = message["id"]
        resp = requests.get(
            f"{base_url}/threads/{thread_id}/messages/{message_id}", headers=headers
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == message_id

    def test_retrieve_nonexistent_returns_404(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        resp = requests.get(
            f"{base_url}/threads/{thread_id}/messages/msg_nonexistent_000",
            headers=headers,
        )
        assert resp.status_code == 404


class TestModifyMessage:
    @pytest.fixture()
    def created_message(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        payload = {"role": "user", "content": "Modify me"}
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/messages", json=payload, headers=headers
        )
        return resp.json(), thread_id

    def test_modify_metadata(self, base_url, headers, created_message):
        message, thread_id = created_message
        message_id = message["id"]
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/messages/{message_id}",
            json={"metadata": {"flag": "modified"}},
            headers=headers,
        )
        assert resp.status_code == 200

    def test_modify_nonexistent_returns_404(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/messages/msg_nonexistent_000",
            json={"metadata": {}},
            headers=headers,
        )
        assert resp.status_code == 404


class TestDeleteMessage:
    @pytest.fixture()
    def created_message(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        payload = {"role": "user", "content": "Delete me"}
        resp = requests.post(
            f"{base_url}/threads/{thread_id}/messages", json=payload, headers=headers
        )
        return resp.json(), thread_id

    def test_delete_existing(self, base_url, headers, created_message):
        message, thread_id = created_message
        message_id = message["id"]
        resp = requests.delete(
            f"{base_url}/threads/{thread_id}/messages/{message_id}", headers=headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == message_id
        assert data["object"] == "thread.message.deleted"
        assert data["deleted"] is True

    def test_delete_nonexistent_returns_404(self, base_url, headers, created_thread):
        thread_id = created_thread["id"]
        resp = requests.delete(
            f"{base_url}/threads/{thread_id}/messages/msg_nonexistent_000",
            headers=headers,
        )
        assert resp.status_code == 404
